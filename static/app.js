(() => {
  "use strict";

  const state = {
    tab: "inventory",
    info: null,
    items: [],
    allItems: [],
    movements: [],
    selectedPdfIds: new Set(),
    activeMoveItem: null,
    activeMoveAction: "remove",
    moveOpenedFromScanner: false,
    scanner: null,
    scannerRunning: false,
    cameras: [],
    currentCameraIndex: 0,
    torchOn: false,
    lastScanCode: "",
    lastScanAt: 0,
    pendingPhotoFile: null,
    removeExistingPhoto: false,
    editingPhotoUrl: "",
  };

  const $ = (id) => document.getElementById(id);

  // --- API helper ---
  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const isJson = (res.headers.get("content-type") || "").includes("application/json");
    const data = isJson ? await res.json() : await res.text();
    if (!res.ok) {
      const msg = (data && data.detail) || (typeof data === "string" && data) || `Erro HTTP ${res.status}`;
      throw new Error(msg);
    }
    return data;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function iconSvg(name, cls = "art-icon art-icon-sm") {
    return `<svg class="${cls}" aria-hidden="true"><use href="#icon-${name}"></use></svg>`;
  }

  function toast(message, type = "info") {
    const container = $("toastContainer");
    const el = document.createElement("div");
    el.className = `toast ${type === "success" ? "toast-success" : type === "danger" ? "toast-danger" : ""}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3400);
  }

  function playBeep(success = true) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = success ? 1046 : 330;
      gain.gain.value = 0.14;
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + (success ? 0.11 : 0.22));
    } catch (_) {
      // ignore audio errors
    }
    if (navigator.vibrate) {
      navigator.vibrate(success ? 80 : [60, 40, 60]);
    }
  }

  function formatDate(isoStr) {
    if (!isoStr) return "";
    const parts = isoStr.replace("T", " ").split(" ");
    const dateParts = (parts[0] || "").split("-");
    if (dateParts.length !== 3) return isoStr;
    const time = (parts[1] || "").slice(0, 5);
    return `${dateParts[2]}/${dateParts[1]}/${dateParts[0]} ${time}`;
  }

  function getSavedOperator() {
    return localStorage.getItem("almox_operator") || "";
  }

  function saveOperator(name) {
    const clean = (name || "").trim();
    localStorage.setItem("almox_operator", clean);
    if ($("globalOperatorInput")) $("globalOperatorInput").value = clean;
    if ($("moveOperatorInput")) $("moveOperatorInput").value = clean;
  }

  // --- Navigation ---
  function switchTab(tabName) {
    const prevTab = state.tab;
    state.tab = tabName;

    document.querySelectorAll(".tab-section").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `tab-${tabName}`);
    });

    document.querySelectorAll(".nav-btn, .mnav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });

    if (prevTab === "scanner" && tabName !== "scanner") {
      stopCamera();
    }

    if (tabName === "inventory") {
      loadInventory();
    } else if (tabName === "history") {
      loadHistory();
    } else if (tabName === "pdf") {
      loadAllItemsForPdf();
    } else if (tabName === "scanner") {
      if (window.isSecureContext && !state.scannerRunning) {
        // Let user start immediately or auto-start gently on mobile
        startCamera();
      }
    }
  }

  // --- Modals ---
  function openModal(id) {
    $(id).classList.remove("hidden");
    document.body.style.overflow = "hidden";
  }

  function closeModal(id) {
    $(id).classList.add("hidden");
    const anyOpen = document.querySelector(".modal:not(.hidden)");
    if (!anyOpen) {
      document.body.style.overflow = "";
    }
  }

  // --- Info & HTTPS check ---
  async function loadInfo() {
    try {
      const info = await api("/api/info");
      state.info = info;

      $("statTotalItems").textContent = info.stats.total_items;
      $("statTotalUnits").textContent = info.stats.total_units;
      $("statLowStock").textContent = info.stats.low_stock_count;
      $("statZeroStock").textContent = info.stats.zero_stock_count;

      populateCategorySelects(info.categories || []);
      checkHttpsBanner(info);
    } catch (err) {
      console.error(err);
    }
  }

  function checkHttpsBanner(info) {
    const isLocalhost = ["localhost", "127.0.0.1"].includes(window.location.hostname);
    if (!window.isSecureContext && !isLocalhost && info && info.https_port) {
      const portPart = info.https_port === 443 ? "" : `:${info.https_port}`;
      const httpsUrl = `https://${window.location.hostname}${portPart}${window.location.pathname}`;
      $("httpsSwitchLink").href = httpsUrl;
      $("httpsBanner").classList.remove("hidden");
    }
  }

  function populateCategorySelects(categories) {
    const filterSel = $("filterCategory");
    const pdfSel = $("pdfCategory");
    const currentFilter = filterSel.value;
    const currentPdf = pdfSel.value;

    const optionsHtml =
      '<option value="">Todas as categorias</option>' +
      categories.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");

    filterSel.innerHTML = optionsHtml;
    pdfSel.innerHTML = optionsHtml;
    filterSel.value = currentFilter;
    pdfSel.value = currentPdf;

    // Also add categories to datalist
    const datalist = $("categorySuggestions");
    const existing = new Set(Array.from(datalist.options).map((o) => o.value.toLowerCase()));
    categories.forEach((cat) => {
      if (!existing.has(cat.toLowerCase())) {
        const opt = document.createElement("option");
        opt.value = cat;
        datalist.appendChild(opt);
      }
    });
  }

  // --- Inventory ---
  let searchTimer = null;

  async function loadInventory() {
    const params = new URLSearchParams();
    const q = $("searchInput").value.trim();
    const category = $("filterCategory").value;
    const status = $("filterStatus").value;
    const sort = $("sortOrder").value;

    if (q) params.set("q", q);
    if (category) params.set("category", category);
    if (status) params.set("status", status);
    if (sort) params.set("sort", sort);

    try {
      const [data] = await Promise.all([api(`/api/items?${params.toString()}`), loadInfo()]);
      state.items = data.items || [];
      renderInventory();
      if (state.tab === "pdf") renderPdfItemsList();
    } catch (err) {
      toast(`Erro ao carregar itens: ${err.message}`, "danger");
    }
  }

  function stockBadge(item) {
    if (item.quantity === 0) {
      return `<span class="badge badge-danger">0 ${escapeHtml(item.unit)} (Zerado)</span>`;
    }
    if (item.min_quantity > 0 && item.quantity <= item.min_quantity) {
      return `<span class="badge badge-warn">${item.quantity} ${escapeHtml(item.unit)} (Baixo)</span>`;
    }
    return `<span class="badge badge-ok">${item.quantity} ${escapeHtml(item.unit)}</span>`;
  }

  function renderInventory() {
    const emptyEl = $("inventoryEmpty");
    const tableWrap = $("inventoryTableWrap");
    const tbody = $("inventoryTableBody");
    const cardsEl = $("inventoryCards");

    if (!state.items.length) {
      emptyEl.classList.remove("hidden");
      tableWrap.classList.add("hidden");
      cardsEl.classList.add("hidden");
      const hasFilter = $("searchInput").value.trim() || $("filterCategory").value || $("filterStatus").value !== "all";
      $("inventoryEmptyText").textContent = hasFilter
        ? "Nenhum item corresponde aos filtros atuais."
        : "Cadastre o primeiro item do almoxarifado para gerar automaticamente o código de barras único.";
      return;
    }

    emptyEl.classList.add("hidden");
    tableWrap.classList.remove("hidden");
    cardsEl.classList.remove("hidden");

    tbody.innerHTML = state.items
      .map((item) => {
        const locHtml = item.location
          ? `<span class="meta-inline">${iconSvg("pin")}<span>${escapeHtml(item.location)}</span></span>`
          : "";
        const catHtml = escapeHtml(item.category);
        const meta = [locHtml, catHtml].filter(Boolean).join(" • ");
        const thumbHtml = item.photo_url
          ? `<img src="${escapeHtml(item.photo_url)}" alt="${escapeHtml(item.name)}" class="item-thumb" data-zoom-photo="${escapeHtml(item.photo_url)}" data-zoom-title="${escapeHtml(item.name)}" loading="lazy" />`
          : "";
        return `
          <tr>
            <td>
              <div class="item-cell-flex">
                ${thumbHtml}
                <div>
                  <div class="item-name-cell">${escapeHtml(item.name)}</div>
                  ${item.description ? `<div class="item-desc-cell">${escapeHtml(item.description)}</div>` : ""}
                </div>
              </div>
            </td>
            <td><span class="code-pill">${escapeHtml(item.barcode)}</span></td>
            <td>${meta || '<span class="muted">—</span>'}</td>
            <td class="num">${stockBadge(item)}</td>
            <td class="actions-col">
              <div class="row-actions">
                <button class="qty-btn qty-btn-minus" title="Retirar estoque" data-quick-move="remove" data-id="${item.id}">−</button>
                <button class="qty-btn qty-btn-plus" title="Adicionar estoque" data-quick-move="add" data-id="${item.id}">+</button>
                <button class="btn btn-outline btn-sm" title="Ver código de barras" data-view-barcode="${item.id}">${iconSvg("tag")}</button>
                <button class="btn btn-outline btn-sm" title="Editar material" data-edit-item="${item.id}">${iconSvg("edit")}</button>
                <button class="btn btn-outline btn-sm" title="Excluir material" data-delete-item="${item.id}">${iconSvg("trash")}</button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");

    cardsEl.innerHTML = state.items
      .map((item) => {
        const locHtml = item.location
          ? `<span class="meta-inline">${iconSvg("pin")}<span>${escapeHtml(item.location)}</span></span>`
          : "";
        const catHtml = escapeHtml(item.category);
        const meta = [locHtml, catHtml].filter(Boolean).join(" • ");
        const thumbHtml = item.photo_url
          ? `<img src="${escapeHtml(item.photo_url)}" alt="${escapeHtml(item.name)}" class="item-thumb item-thumb-lg" data-zoom-photo="${escapeHtml(item.photo_url)}" data-zoom-title="${escapeHtml(item.name)}" loading="lazy" />`
          : "";
        return `
          <div class="item-card">
            <div class="item-card-top">
              <div class="item-cell-flex">
                ${thumbHtml}
                <div>
                  <h3 class="item-card-title">${escapeHtml(item.name)}</h3>
                  <span class="code-pill">${escapeHtml(item.barcode)}</span>
                </div>
              </div>
              <div>${stockBadge(item)}</div>
            </div>
            <div class="item-card-meta">${meta || "Sem localização definida"}</div>
            <div class="item-card-actions">
              <button class="btn btn-primary btn-sm" data-quick-move="remove" data-id="${item.id}">− Retirar</button>
              <button class="btn btn-secondary btn-sm" data-quick-move="add" data-id="${item.id}">+ Entrar</button>
              <button class="btn btn-outline btn-sm" data-view-barcode="${item.id}" title="Código de barras">${iconSvg("tag")}</button>
              <button class="btn btn-outline btn-sm" data-edit-item="${item.id}" title="Editar">${iconSvg("edit")}</button>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function findItemById(id) {
    return state.items.find((i) => Number(i.id) === Number(id)) || null;
  }

  // --- Create / Edit Item ---
  function updatePhotoPreview(url, isNewFile = false) {
    const wrap = $("photoPreviewWrap");
    const img = $("photoPreviewImg");
    const removeBtn = $("btnRemovePhoto");
    const btnText = $("photoUploadBtnText");
    if (url) {
      img.src = url;
      wrap.classList.remove("hidden");
      removeBtn.classList.remove("hidden");
      btnText.textContent = isNewFile ? "Trocar Foto Selecionada" : "Trocar Foto";
    } else {
      img.src = "";
      wrap.classList.add("hidden");
      removeBtn.classList.add("hidden");
      btnText.textContent = "Escolher ou Tirar Foto";
    }
  }

  function resetItemForm() {
    $("itemIdField").value = "";
    $("itemForm").reset();
    $("fieldQuantity").value = "0";
    $("fieldMinQuantity").value = "3";
    $("fieldPhoto").value = "";
    state.pendingPhotoFile = null;
    state.removeExistingPhoto = false;
    state.editingPhotoUrl = "";
    updatePhotoPreview("");
    $("formTitle").textContent = "Cadastrar Novo Material";
    $("formSubtitle").textContent = "Um código de barras único será gerado automaticamente se você deixar o campo em branco.";
    $("btnSubmitItem").innerHTML = `${iconSvg("save", "art-icon art-icon-sm art-icon-light")}<span>Cadastrar Material e Gerar Código</span>`;
    $("btnCancelEdit").classList.add("hidden");
  }

  function startEditItem(item) {
    $("itemIdField").value = item.id;
    $("fieldName").value = item.name;
    $("fieldBarcode").value = item.barcode;
    $("fieldCategory").value = item.category || "Geral";
    $("fieldLocation").value = item.location || "";
    $("fieldUnit").value = item.unit || "pct";
    $("fieldQuantity").value = item.quantity;
    $("fieldMinQuantity").value = item.min_quantity;
    $("fieldDescription").value = item.description || "";
    $("fieldPhoto").value = "";
    state.pendingPhotoFile = null;
    state.removeExistingPhoto = false;
    state.editingPhotoUrl = item.photo_url || "";
    updatePhotoPreview(state.editingPhotoUrl, false);
    $("formTitle").textContent = `Editar Material — ${item.name}`;
    $("formSubtitle").textContent = `Código atual: ${item.barcode}`;
    $("btnSubmitItem").innerHTML = `${iconSvg("save", "art-icon art-icon-sm art-icon-light")}<span>Salvar Alterações</span>`;
    $("btnCancelEdit").classList.remove("hidden");
    switchTab("create");
  }

  async function uploadItemPhoto(itemId, file) {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`/api/items/${itemId}/photo`, {
      method: "POST",
      body: fd,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error((data && data.detail) || "Erro ao enviar foto.");
    }
    return data.item;
  }

  async function handleItemFormSubmit(e) {
    e.preventDefault();
    const editingId = $("itemIdField").value.trim();
    const payload = {
      name: $("fieldName").value.trim(),
      barcode: $("fieldBarcode").value.trim() || null,
      category: $("fieldCategory").value.trim() || "Geral",
      location: $("fieldLocation").value.trim(),
      unit: $("fieldUnit").value || "pct",
      quantity: Math.max(0, parseInt($("fieldQuantity").value || "0", 10) || 0),
      min_quantity: Math.max(0, parseInt($("fieldMinQuantity").value || "0", 10) || 0),
      description: $("fieldDescription").value.trim(),
      operator: getSavedOperator(),
    };

    try {
      let savedItem;
      if (editingId) {
        const res = await api(`/api/items/${editingId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        savedItem = res.item;
        if (state.pendingPhotoFile) {
          savedItem = await uploadItemPhoto(savedItem.id, state.pendingPhotoFile);
        } else if (state.removeExistingPhoto) {
          const delRes = await api(`/api/items/${savedItem.id}/photo`, { method: "DELETE" });
          savedItem = delRes.item;
        }
        toast(`Material "${savedItem.name}" atualizado!`, "success");
        resetItemForm();
        await loadInventory();
        switchTab("inventory");
      } else {
        const res = await api("/api/items", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        savedItem = res.item;
        if (state.pendingPhotoFile) {
          savedItem = await uploadItemPhoto(savedItem.id, state.pendingPhotoFile);
        }
        toast(`Material cadastrado! Código gerado: ${savedItem.barcode}`, "success");
        resetItemForm();
        await loadInventory();
        openBarcodeModal(savedItem);
      }
    } catch (err) {
      toast(err.message, "danger");
    }
  }

  async function handleDeleteItem(id) {
    const item = findItemById(id);
    if (!item) return;
    if (!window.confirm(`Tem certeza que deseja excluir "${item.name}" (${item.barcode})?`)) {
      return;
    }
    try {
      await api(`/api/items/${id}`, { method: "DELETE" });
      state.selectedPdfIds.delete(Number(id));
      toast(`Item "${item.name}" excluído.`, "info");
      await loadInventory();
    } catch (err) {
      toast(err.message, "danger");
    }
  }

  // --- Barcode Individual Modal ---
  function openBarcodeModal(item) {
    const encoded = encodeURIComponent(item.barcode);
    $("barcodeModalTitle").textContent = item.name;
    $("barcodeModalMeta").textContent = [item.location ? `Local: ${item.location}` : "", item.category]
      .filter(Boolean)
      .join(" • ");
    $("barcodeModalImg").src = `/api/barcode/${encoded}.svg`;
    $("barcodeModalCode").textContent = item.barcode;
    $("btnDownloadBarcodePng").href = `/api/barcode/${encoded}.png`;
    $("btnDownloadBarcodePng").download = `codigo-${item.barcode}.png`;
    $("btnDownloadSinglePdf").href = `/api/pdf/barcodes?ids=${item.id}&layout=large`;
    openModal("barcodeModal");
  }

  // --- Stock Move Modal ---
  function openMoveModal(item, action = "remove", fromScanner = false) {
    state.activeMoveItem = item;
    state.moveOpenedFromScanner = fromScanner;
    $("moveItemBarcode").textContent = item.barcode;
    $("moveModalTitle").textContent = item.name;
    $("moveItemMeta").textContent = [item.location ? `📍 ${item.location}` : "", item.category]
      .filter(Boolean)
      .join(" • ");
    const photoEl = $("moveItemPhoto");
    if (item.photo_url) {
      photoEl.src = item.photo_url;
      photoEl.alt = item.name;
      photoEl.classList.remove("hidden");
    } else {
      photoEl.src = "";
      photoEl.classList.add("hidden");
    }
    $("moveCurrentQty").textContent = item.quantity;
    $("moveItemUnit").textContent = item.unit;
    $("moveAmountInput").value = "1";
    $("moveOperatorInput").value = getSavedOperator();
    $("moveNoteInput").value = "";
    $("moveError").classList.add("hidden");

    // If item has 0 stock and opened from scanner, default to 'add' so user doesn't hit an immediate error
    const initialAction = fromScanner && item.quantity === 0 ? "add" : action;
    setMoveAction(initialAction);
    openModal("moveModal");
  }

  function setMoveAction(action) {
    state.activeMoveAction = action;
    $("btnActionRemove").classList.toggle("active", action === "remove");
    $("btnActionAdd").classList.toggle("active", action === "add");
    const confirmBtn = $("btnConfirmMove");
    if (action === "remove") {
      confirmBtn.className = "btn btn-primary btn-lg";
      confirmBtn.textContent = "Confirmar Retirada";
    } else {
      confirmBtn.className = "btn btn-success btn-lg";
      confirmBtn.textContent = "Confirmar Entrada";
    }
    updateMovePreview();
  }

  function updateMovePreview() {
    const item = state.activeMoveItem;
    if (!item) return;
    const amount = Math.max(0, parseInt($("moveAmountInput").value || "0", 10) || 0);
    const current = Number(item.quantity);
    const next = state.activeMoveAction === "add" ? current + amount : current - amount;
    const previewBar = $("movePreviewBar");
    const previewVal = $("movePreviewValue");
    const confirmBtn = $("btnConfirmMove");

    if (amount <= 0) {
      previewBar.classList.add("preview-danger");
      previewVal.textContent = "Informe uma quantidade maior que 0";
      confirmBtn.disabled = true;
    } else if (next < 0) {
      previewBar.classList.add("preview-danger");
      previewVal.textContent = `Estoque insuficiente (máx. retirada: ${current} ${item.unit})`;
      confirmBtn.disabled = true;
    } else {
      previewBar.classList.remove("preview-danger");
      previewVal.textContent = `${current} → ${next} ${item.unit}`;
      confirmBtn.disabled = false;
    }
  }

  async function confirmStockMove() {
    const item = state.activeMoveItem;
    if (!item) return;
    const amount = parseInt($("moveAmountInput").value || "0", 10);
    const operator = $("moveOperatorInput").value.trim();
    const note = $("moveNoteInput").value.trim();
    if (operator) saveOperator(operator);

    $("moveError").classList.add("hidden");
    $("btnConfirmMove").disabled = true;

    try {
      const res = await api(`/api/items/${item.id}/move`, {
        method: "POST",
        body: JSON.stringify({
          action: state.activeMoveAction,
          amount,
          operator,
          note,
        }),
      });
      playBeep(true);
      const verb = state.activeMoveAction === "add" ? "Adicionado(s)" : "Retirado(s)";
      toast(
        `${verb} ${amount} ${res.item.unit} de "${res.item.name}". Estoque atual: ${res.item.quantity} ${res.item.unit}.`,
        "success"
      );
      closeModal("moveModal");
      await loadInventory();
      if (state.tab === "history") await loadHistory();
      if (state.moveOpenedFromScanner && state.tab === "scanner") {
        // Resume camera ready for the next barcode
        setTimeout(() => {
          if (state.tab === "scanner" && !state.scannerRunning) {
            startCamera();
          }
        }, 350);
      }
    } catch (err) {
      $("moveError").textContent = err.message;
      $("moveError").classList.remove("hidden");
      $("btnConfirmMove").disabled = false;
    }
  }

  // --- Camera Barcode Scanner ---
  function setScannerBadge(text, cls) {
    const b = $("scannerStatusBadge");
    b.textContent = text;
    b.className = `badge ${cls}`;
  }

  function showScannerError(msg) {
    const el = $("scannerError");
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
    } else {
      el.textContent = msg;
      el.classList.remove("hidden");
    }
  }

  async function startCamera() {
    showScannerError("");
    if (typeof Html5Qrcode === "undefined") {
      showScannerError("Biblioteca de leitura não carregou. Recarregue a página.");
      return;
    }

    if (!window.isSecureContext && !["localhost", "127.0.0.1"].includes(window.location.hostname)) {
      showScannerError(
        "O navegador bloqueou a câmera porque o acesso está em HTTP. Clique em 'Abrir em HTTPS' no topo da página ou use o botão 'Ler por Foto'."
      );
      setScannerBadge("Requer HTTPS", "badge-warn");
      return;
    }

    if (state.scannerRunning) return;

    try {
      setScannerBadge("Iniciando...", "badge-warn");
      if (!state.scanner) {
        const formats = typeof Html5QrcodeSupportedFormats !== "undefined"
          ? [
              Html5QrcodeSupportedFormats.CODE_128,
              Html5QrcodeSupportedFormats.EAN_13,
              Html5QrcodeSupportedFormats.EAN_8,
              Html5QrcodeSupportedFormats.CODE_39,
              Html5QrcodeSupportedFormats.UPC_A,
              Html5QrcodeSupportedFormats.UPC_E,
              Html5QrcodeSupportedFormats.ITF,
              Html5QrcodeSupportedFormats.QR_CODE,
            ]
          : undefined;
        state.scanner = new Html5Qrcode("qr-reader", formats ? { formatsToSupport: formats, verbose: false } : false);
      }

      if (!state.cameras.length) {
        try {
          const devs = await Html5Qrcode.getCameras();
          state.cameras = devs || [];
          // Prefer rear camera
          const backIdx = state.cameras.findIndex((c) => /back|traseira|rear|environment/i.test(c.label || ""));
          state.currentCameraIndex = backIdx >= 0 ? backIdx : Math.max(0, state.cameras.length - 1);
        } catch (_) {
          state.cameras = [];
        }
      }

      const cameraConfig =
        state.cameras.length > 0
          ? state.cameras[state.currentCameraIndex].id
          : { facingMode: "environment" };

      const scanConfig = {
        fps: 12,
        qrbox: (viewW, viewH) => {
          const width = Math.min(Math.floor(viewW * 0.86), 340);
          const height = Math.min(Math.floor(viewH * 0.42), 150);
          return { width: Math.max(180, width), height: Math.max(100, height) };
        },
        aspectRatio: 1.5,
      };

      await state.scanner.start(cameraConfig, scanConfig, onBarcodeDetected, () => {});
      state.scannerRunning = true;
      state.torchOn = false;

      $("cameraPlaceholder").classList.add("hidden");
      $("btnStartCamera").classList.add("hidden");
      $("btnStopCamera").classList.remove("hidden");
      $("btnSwitchCamera").classList.toggle("hidden", state.cameras.length < 2);
      setScannerBadge("Lendo...", "badge-ok");

      // Check torch capability if supported
      try {
        const caps = state.scanner.getRunningTrackCameraCapabilities();
        const hasTorch = caps && caps.torchFeature && caps.torchFeature().isSupported();
        $("btnToggleTorch").classList.toggle("hidden", !hasTorch);
      } catch (_) {
        $("btnToggleTorch").classList.add("hidden");
      }
    } catch (err) {
      state.scannerRunning = false;
      setScannerBadge("Erro", "badge-danger");
      const msg = String(err && err.message ? err.message : err);
      if (/NotAllowedError|Permission/i.test(msg)) {
        showScannerError("Permissão da câmera negada. Libere a câmera nas configurações do navegador ou use 'Ler por Foto'.");
      } else if (/NotFoundError|no camera/i.test(msg)) {
        showScannerError("Nenhuma câmera encontrada neste aparelho. Use o campo de busca manual ou 'Ler por Foto'.");
      } else {
        showScannerError(`Não foi possível abrir a câmera ao vivo (${msg}). Você pode usar o botão 'Ler por Foto'.`);
      }
    }
  }

  async function stopCamera() {
    if (state.scanner && state.scannerRunning) {
      try {
        await state.scanner.stop();
      } catch (_) {
        // ignore
      }
    }
    state.scannerRunning = false;
    state.torchOn = false;
    $("cameraPlaceholder").classList.remove("hidden");
    $("btnStartCamera").classList.remove("hidden");
    $("btnStopCamera").classList.add("hidden");
    $("btnSwitchCamera").classList.add("hidden");
    $("btnToggleTorch").classList.add("hidden");
    setScannerBadge("Parado", "badge-neutral");
  }

  async function switchCamera() {
    if (state.cameras.length < 2) return;
    await stopCamera();
    state.currentCameraIndex = (state.currentCameraIndex + 1) % state.cameras.length;
    await startCamera();
  }

  async function toggleTorch() {
    if (!state.scanner || !state.scannerRunning) return;
    try {
      const caps = state.scanner.getRunningTrackCameraCapabilities();
      const torch = caps.torchFeature();
      state.torchOn = !state.torchOn;
      await torch.apply(state.torchOn);
      $("btnToggleTorch").innerHTML = `${iconSvg("torch")}<span>${state.torchOn ? "Lanterna ON" : "Lanterna"}</span>`;
    } catch (_) {
      toast("Lanterna não suportada neste aparelho.", "info");
    }
  }

  async function onBarcodeDetected(decodedText) {
    const code = (decodedText || "").trim();
    if (!code) return;
    const now = Date.now();
    if (code === state.lastScanCode && now - state.lastScanAt < 1800) {
      return;
    }
    state.lastScanCode = code;
    state.lastScanAt = now;

    await stopCamera();
    await lookupBarcodeAndOpen(code, true);
  }

  async function handlePhotoScan(event) {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (!file) return;
    showScannerError("");
    await stopCamera();

    try {
      setScannerBadge("Analisando foto...", "badge-warn");
      if (!state.scanner) {
        state.scanner = new Html5Qrcode("qr-reader", false);
      }
      const decoded = await state.scanner.scanFile(file, false);
      setScannerBadge("Lido!", "badge-ok");
      await lookupBarcodeAndOpen(decoded.trim(), true);
    } catch (err) {
      setScannerBadge("Não lido", "badge-danger");
      showScannerError("Não foi possível ler um código de barras nessa foto. Tente chegar mais perto e focar bem nas barras.");
    }
  }

  async function lookupBarcodeAndOpen(code, fromScanner = false) {
    const cleaned = (code || "").trim();
    if (!cleaned) return;

    try {
      const data = await api(`/api/items/barcode/${encodeURIComponent(cleaned)}`);
      playBeep(true);
      openMoveModal(data.item, "remove", fromScanner);
    } catch (err) {
      playBeep(false);
      $("notFoundCodeText").textContent = cleaned.toUpperCase();
      openModal("notFoundModal");
    }
  }

  // --- PDF Tab ---
  function buildPdfUrl(inline = false, forceAll = false) {
    const params = new URLSearchParams();
    params.set("layout", $("pdfLayout").value || "standard");
    params.set("copies", String(Math.max(1, parseInt($("pdfCopies").value || "1", 10) || 1)));
    const cat = $("pdfCategory").value;
    if (!forceAll && cat) params.set("category", cat);
    if (!forceAll && state.selectedPdfIds.size > 0) {
      params.set("ids", Array.from(state.selectedPdfIds).join(","));
    }
    if (inline) params.set("inline", "1");
    return `/api/pdf/barcodes?${params.toString()}`;
  }

  async function loadAllItemsForPdf() {
    try {
      const data = await api("/api/items?sort=name");
      state.allItems = data.items || [];
      renderPdfItemsList();
    } catch (err) {
      toast(`Erro ao carregar lista de etiquetas: ${err.message}`, "danger");
    }
  }

  function renderPdfItemsList() {
    const container = $("pdfItemsList");
    const cat = $("pdfCategory").value;
    const source = state.allItems.length ? state.allItems : state.items;
    const list = cat
      ? source.filter((i) => (i.category || "").toLowerCase() === cat.toLowerCase())
      : source;

    if (!list.length) {
      container.innerHTML = '<p class="muted">Nenhum item disponível para gerar etiquetas.</p>';
      return;
    }

    container.innerHTML = list
      .map((item) => {
        const checked = state.selectedPdfIds.has(Number(item.id)) ? "checked" : "";
        return `
          <label class="pdf-item-check">
            <input type="checkbox" data-pdf-id="${item.id}" ${checked} />
            <div>
              <div><strong>${escapeHtml(item.name)}</strong></div>
              <div class="small muted">${escapeHtml(item.barcode)}${item.location ? ` • ${escapeHtml(item.location)}` : ""}</div>
            </div>
          </label>
        `;
      })
      .join("");
  }

  // --- History ---
  async function loadHistory() {
    const type = $("historyTypeFilter").value;
    const params = new URLSearchParams({ limit: "120" });
    if (type) params.set("type", type);

    try {
      const data = await api(`/api/movements?${params.toString()}`);
      state.movements = data.movements || [];
      renderHistory();
    } catch (err) {
      toast(`Erro ao carregar histórico: ${err.message}`, "danger");
    }
  }

  function renderHistory() {
    const el = $("historyList");
    if (!state.movements.length) {
      el.innerHTML = '<p class="muted text-center">Nenhuma movimentação registrada ainda.</p>';
      return;
    }

    const typeLabels = {
      entrada: { label: "Entrada", cls: "badge-ok" },
      saida: { label: "Retirada", cls: "badge-danger" },
      cadastro: { label: "Cadastro", cls: "badge-neutral" },
      ajuste: { label: "Ajuste", cls: "badge-warn" },
    };

    el.innerHTML = state.movements
      .map((m) => {
        const meta = typeLabels[m.type] || { label: m.type, cls: "badge-neutral" };
        const sign = m.delta > 0 ? "+" : "";
        const deltaCls = m.delta > 0 ? "delta-pos" : m.delta < 0 ? "delta-neg" : "delta-zero";
        const extra = [
          formatDate(m.created_at),
          m.operator ? `Por: ${escapeHtml(m.operator)}` : "",
          m.note ? `Obs: ${escapeHtml(m.note)}` : "",
        ]
          .filter(Boolean)
          .join(" • ");

        return `
          <div class="history-row">
            <div class="history-main">
              <div>
                <span class="badge ${meta.cls}">${meta.label}</span>
                <strong>${escapeHtml(m.item_name)}</strong>
                <span class="code-pill">${escapeHtml(m.barcode)}</span>
              </div>
              <div class="history-meta">${extra}</div>
            </div>
            <div class="text-right">
              <div class="history-delta ${deltaCls}">${sign}${m.delta}</div>
              <div class="history-meta">${m.previous_qty} → ${m.new_qty}</div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  // --- Connect Mobile Modal ---
  async function openConnectModal() {
    await loadInfo();
    const info = state.info;
    const primaryUrl = (info && info.primary_mobile_url) || window.location.origin;
    $("connectQrImg").src = `/api/qr-access.svg?url=${encodeURIComponent(primaryUrl)}`;

    const entries = [];
    if (info && info.domain_url) {
      const ok = info.domain_info && info.domain_info.points_here;
      entries.push({
        label: ok ? "Domínio local (ativo)" : "Domínio local",
        url: info.domain_url,
      });
    }
    const lanUrls = (info && info.https_urls && info.https_urls.length) ? info.https_urls : [primaryUrl];
    lanUrls.forEach((u, idx) => {
      entries.push({ label: idx === 0 ? "Celular (Wi-Fi)" : "Rede alternativa", url: u });
    });

    $("connectUrlsList").innerHTML = entries
      .map(
        (entry) => `
          <div class="connect-url-row">
            <div class="text-left">
              <div class="small muted">${escapeHtml(entry.label)}</div>
              <div>${escapeHtml(entry.url)}</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" data-copy-url="${escapeHtml(entry.url)}">Copiar</button>
          </div>
        `
      )
      .join("");

    const toggle = $("autostartToggle");
    if (info && info.autostart) {
      toggle.checked = Boolean(info.autostart.enabled);
      toggle.disabled = !info.autostart.supported;
      $("autostartDesc").textContent = info.autostart.enabled
        ? "Ativo — o servidor abre automaticamente ao ligar o Windows."
        : "Desativado — ative para iniciar automaticamente com o Windows.";
    }

    openModal("connectModal");
  }

  // --- Event wiring ---
  function bindEvents() {
    // Tab switching
    document.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.querySelectorAll("[data-go-tab]").forEach((el) => {
      el.addEventListener("click", () => switchTab(el.dataset.goTab));
    });

    // Stat card quick filter
    document.querySelectorAll("[data-filter-status]").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("filterStatus").value = btn.dataset.filterStatus;
        loadInventory();
      });
    });

    // Inventory filters
    $("searchInput").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadInventory, 180);
    });
    $("filterCategory").addEventListener("change", loadInventory);
    $("filterStatus").addEventListener("change", loadInventory);
    $("sortOrder").addEventListener("change", loadInventory);

    // Delegated inventory actions
    document.addEventListener("click", (e) => {
      const quickMoveBtn = e.target.closest("[data-quick-move]");
      if (quickMoveBtn) {
        const item = findItemById(quickMoveBtn.dataset.id);
        if (item) openMoveModal(item, quickMoveBtn.dataset.quickMove, false);
        return;
      }
      const viewBcBtn = e.target.closest("[data-view-barcode]");
      if (viewBcBtn) {
        const item = findItemById(viewBcBtn.dataset.viewBarcode);
        if (item) openBarcodeModal(item);
        return;
      }
      const editBtn = e.target.closest("[data-edit-item]");
      if (editBtn) {
        const item = findItemById(editBtn.dataset.editItem);
        if (item) startEditItem(item);
        return;
      }
      const delBtn = e.target.closest("[data-delete-item]");
      if (delBtn) {
        handleDeleteItem(delBtn.dataset.deleteItem);
        return;
      }
      const zoomThumb = e.target.closest("[data-zoom-photo]");
      if (zoomThumb) {
        $("photoModalTitle").textContent = zoomThumb.dataset.zoomTitle || "Foto do Material";
        $("photoModalImg").src = zoomThumb.dataset.zoomPhoto;
        openModal("photoModal");
        return;
      }
      const closeBtn = e.target.closest("[data-close-modal]");
      if (closeBtn) {
        closeModal(closeBtn.dataset.closeModal);
        return;
      }
      const copyBtn = e.target.closest("[data-copy-url]");
      if (copyBtn) {
        const url = copyBtn.dataset.copyUrl;
        if (navigator.clipboard) {
          navigator.clipboard.writeText(url).then(() => toast("Endereço copiado!", "success"));
        } else {
          toast(url, "info");
        }
      }
    });

    // Photo upload picker
    $("fieldPhoto").addEventListener("change", (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      state.pendingPhotoFile = file;
      state.removeExistingPhoto = false;
      const previewUrl = URL.createObjectURL(file);
      updatePhotoPreview(previewUrl, true);
    });
    $("btnRemovePhoto").addEventListener("click", () => {
      $("fieldPhoto").value = "";
      state.pendingPhotoFile = null;
      if (state.editingPhotoUrl) {
        state.removeExistingPhoto = true;
      }
      updatePhotoPreview("");
    });

    // Autostart toggle
    $("autostartToggle").addEventListener("change", async (e) => {
      const wantEnabled = e.target.checked;
      e.target.disabled = true;
      try {
        const res = await api("/api/system/autostart", {
          method: "POST",
          body: JSON.stringify({ enabled: wantEnabled }),
        });
        e.target.checked = Boolean(res.enabled);
        $("autostartDesc").textContent = res.enabled
          ? "Ativo — o servidor abre automaticamente ao ligar o Windows."
          : "Desativado — ative para iniciar automaticamente com o Windows.";
        toast(res.message || "Configuração atualizada!", "success");
      } catch (err) {
        e.target.checked = !wantEnabled;
        toast(err.message, "danger");
      } finally {
        e.target.disabled = false;
      }
    });

    // Item form
    $("itemForm").addEventListener("submit", handleItemFormSubmit);
    $("btnResetForm").addEventListener("click", (e) => {
      e.preventDefault();
      resetItemForm();
    });

    // Quick format / gramature / ink chips for stationery name
    document.querySelectorAll("[data-append-name]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const input = $("fieldName");
        const token = btn.dataset.appendName;
        const cur = input.value.trim();
        const isInkBrand = token === "Canon" || token === "HP";
        if (!cur) {
          input.value = isInkBrand ? `Tinta ${token}` : `Pacote Folhas ${token}`;
        } else if (!cur.toLowerCase().includes(token.toLowerCase())) {
          input.value = `${cur} ${token}`;
        }
        if (isInkBrand && !$("fieldCategory").value.trim()) {
          $("fieldCategory").value = `Tintas ${token}`;
          $("fieldUnit").value = "fr";
        }
        input.focus();
      });
    });

    // Optional seed catalog button in empty state
    if ($("btnSeedCatalog")) {
      $("btnSeedCatalog").addEventListener("click", async () => {
        try {
          const res = await api("/api/seed/papelaria", { method: "POST" });
          toast(`${res.created_count} insumos da papelaria cadastrados!`, "success");
          await loadInventory();
        } catch (err) {
          toast(err.message, "danger");
        }
      });
    }
    $("btnCancelEdit").addEventListener("click", () => {
      resetItemForm();
      switchTab("inventory");
    });
    $("btnAutoBarcodeClear").addEventListener("click", () => {
      $("fieldBarcode").value = "";
      $("fieldBarcode").focus();
      toast("Um código único será gerado automaticamente ao salvar.", "info");
    });

    // Move Modal controls
    $("btnActionRemove").addEventListener("click", () => setMoveAction("remove"));
    $("btnActionAdd").addEventListener("click", () => setMoveAction("add"));
    $("moveAmountInput").addEventListener("input", updateMovePreview);
    document.querySelectorAll("[data-step]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const step = parseInt(btn.dataset.step, 10);
        const cur = parseInt($("moveAmountInput").value || "1", 10) || 1;
        $("moveAmountInput").value = String(Math.max(1, cur + step));
        updateMovePreview();
      });
    });
    document.querySelectorAll("[data-set-amount]").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("moveAmountInput").value = btn.dataset.setAmount;
        updateMovePreview();
      });
    });
    $("btnConfirmMove").addEventListener("click", confirmStockMove);

    // Scanner controls
    $("btnStartCamera").addEventListener("click", startCamera);
    $("btnStopCamera").addEventListener("click", stopCamera);
    $("btnSwitchCamera").addEventListener("click", switchCamera);
    $("btnToggleTorch").addEventListener("click", toggleTorch);
    $("photoScanInput").addEventListener("change", handlePhotoScan);

    $("manualBarcodeForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const code = $("manualBarcodeInput").value.trim();
      if (!code) return;
      $("manualBarcodeInput").value = "";
      lookupBarcodeAndOpen(code, false);
    });

    $("globalOperatorInput").value = getSavedOperator();
    $("globalOperatorInput").addEventListener("change", (e) => saveOperator(e.target.value));

    // Not Found Modal
    $("btnNotFoundRescan").addEventListener("click", () => {
      closeModal("notFoundModal");
      if (state.tab === "scanner") startCamera();
    });
    $("btnNotFoundCreate").addEventListener("click", () => {
      const code = $("notFoundCodeText").textContent.trim();
      closeModal("notFoundModal");
      resetItemForm();
      $("fieldBarcode").value = code;
      switchTab("create");
      $("fieldName").focus();
    });

    // PDF Tab
    $("btnDownloadAllPdf").addEventListener("click", () => {
      window.location.href = buildPdfUrl(false, true);
    });
    $("btnPreviewPdf").addEventListener("click", () => {
      window.open(buildPdfUrl(true, false), "_blank");
    });
    $("btnDownloadSelectedPdf").addEventListener("click", () => {
      window.location.href = buildPdfUrl(false, false);
    });
    $("pdfCategory").addEventListener("change", renderPdfItemsList);
    $("pdfItemsList").addEventListener("change", (e) => {
      const cb = e.target.closest("[data-pdf-id]");
      if (!cb) return;
      const id = Number(cb.dataset.pdfId);
      if (cb.checked) state.selectedPdfIds.add(id);
      else state.selectedPdfIds.delete(id);
    });
    $("btnPdfSelectAll").addEventListener("click", () => {
      $("pdfItemsList")
        .querySelectorAll("[data-pdf-id]")
        .forEach((cb) => {
          cb.checked = true;
          state.selectedPdfIds.add(Number(cb.dataset.pdfId));
        });
    });
    $("btnPdfClearSelection").addEventListener("click", () => {
      state.selectedPdfIds.clear();
      $("pdfItemsList")
        .querySelectorAll("[data-pdf-id]")
        .forEach((cb) => (cb.checked = false));
    });

    // History
    $("historyTypeFilter").addEventListener("change", loadHistory);
    $("btnRefreshHistory").addEventListener("click", loadHistory);

    // Connect modal
    $("btnOpenConnect").addEventListener("click", openConnectModal);

    // Escape key closes modals
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        document.querySelectorAll(".modal:not(.hidden)").forEach((m) => closeModal(m.id));
      }
    });
  }

  // Init
  bindEvents();
  loadInventory();
})();
