@echo off
chcp 65001 >nul
:: Solicita permissao de Administrador automaticamente para editar o arquivo hosts e o Firewall do Windows
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Solicitando permissao de Administrador para configurar almoxarifadoartemisia.com...
    powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo.
echo Configurando dominio local almoxarifadoartemisia.com neste computador...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$hosts = 'C:\Windows\System32\drivers\etc\hosts'; ^
   $content = Get-Content $hosts -Raw; ^
   if ($content -notmatch '(?m)^\s*127\.0\.0\.1\s+almoxarifadoartemisia\.com') { ^
     Add-Content -Path $hosts -Value \"`r`n127.0.0.1 almoxarifadoartemisia.com www.almoxarifadoartemisia.com\"; ^
     Write-Host 'Dominio almoxarifadoartemisia.com adicionado ao arquivo hosts!' -ForegroundColor Green ^
   } else { ^
     Write-Host 'Dominio almoxarifadoartemisia.com ja estava configurado no hosts.' -ForegroundColor Yellow ^
   }; ^
   ipconfig /flushdns | Out-Null"

echo.
echo Liberando portas 80, 443, 8000 e 8443 no Firewall do Windows (Redes Privadas)...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "foreach ($p in 80,443,8000,8443) { ^
     $name = \"Almoxarifado Artemisia TCP $p\"; ^
     if (-not (Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue)) { ^
       New-NetFirewallRule -DisplayName $name -Direction Inbound -Protocol TCP -LocalPort $p -Action Allow -Profile Private | Out-Null; ^
       Write-Host \"Regra criada: $name\" -ForegroundColor Green ^
     } else { ^
       Write-Host \"Regra ja existe: $name\" -ForegroundColor Yellow ^
     } ^
   }"

echo.
echo Tudo pronto! Agora voce pode acessar https://almoxarifadoartemisia.com neste computador.
echo (Para usar esse mesmo nome nos celulares do Wi-Fi, aponte almoxarifadoartemisia.com para o IP deste PC no DNS do roteador.)
echo.
pause
