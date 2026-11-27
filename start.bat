@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [Boardroom] .venv nao encontrado. Rode primeiro:
    echo   python -m venv .venv
    echo   .venv\Scripts\activate
    echo   pip install -r requirements.txt
    exit /b 1
)

if exist "boardroom.pid" (
    set /p OLDPID=<boardroom.pid
    tasklist /FI "PID eq !OLDPID!" 2>NUL | find /I "!OLDPID!" >NUL
    if not errorlevel 1 (
        echo [Boardroom] Ja esta em execucao ^(PID !OLDPID!^). Rode stop.bat primeiro se quiser reiniciar.
        exit /b 1
    ) else (
        del "boardroom.pid"
    )
)

:: --- LLM: Gyro-S via Strata na porta 8080 (chat, assistente e visao) ---
curl.exe -sf -m 3 -o nul http://127.0.0.1:8080/running
if not errorlevel 1 (
    echo [Boardroom] Ha um llama-swap ocupando a porta 8080. Feche-o antes: o Gyro usa essa porta.
    exit /b 1
)
curl.exe -sf -m 3 -o nul http://127.0.0.1:8080/health
if errorlevel 1 (
    echo [Boardroom] Subindo o Gyro-S ^(Strata^) na porta 8080...
    call F:\LLMs\run_llama.bat gyro
) else (
    echo [Boardroom] Gyro-S ja esta no ar na porta 8080.
)

:: --- Embeddings: llama-swap na porta 8090 (so o nomic-embed e chamado) ---
curl.exe -sf -m 3 -o nul http://127.0.0.1:8090/running
if errorlevel 1 (
    echo [Boardroom] Subindo o llama-swap de embeddings na porta 8090...
    start "llama-swap-embeddings" /min /d "C:\Users\guilh\llama-swap" llama-swap.exe --config config.yaml --listen 127.0.0.1:8090
)

powershell -NoProfile -Command ^
    "$p = Start-Process -FilePath '.venv\Scripts\python.exe' -ArgumentList '-m','uvicorn','app.main:app','--host','0.0.0.0','--port','8000' -WindowStyle Hidden -RedirectStandardOutput 'boardroom.log' -RedirectStandardError 'boardroom.err.log' -PassThru; Set-Content -Path 'boardroom.pid' -Value $p.Id -NoNewline"

if not exist "boardroom.pid" (
    echo [Boardroom] Falha ao iniciar o servidor. Veja boardroom.err.log.
    exit /b 1
)

set /p PID=<boardroom.pid
if "!PID!"=="" (
    echo [Boardroom] Falha ao iniciar o servidor ^(pid file vazio^). Veja boardroom.err.log.
    del "boardroom.pid"
    exit /b 1
)
echo ======================================================================
echo  [Boardroom] Servidor iniciado com sucesso ^(PID !PID!^)
echo ======================================================================
echo.
echo  Acesso neste computador:
echo    http://localhost:8000
echo.
echo  Acesso de outros aparelhos na mesma rede WiFi / local:
.venv\Scripts\python.exe -c "import socket; ips = socket.gethostbyname_ex(socket.gethostname())[2]; print('\n'.join(f'   http://{ip}:8000' for ip in ips if not ip.startswith(('127.', '169.254.'))))"
echo.
echo  Logs: boardroom.log / boardroom.err.log
echo ======================================================================
echo.

timeout /t 2 /nobreak >nul
start "" http://localhost:8000

echo  O servidor continua rodando em segundo plano mesmo depois de fechar esta janela.
echo  Rode stop.bat para pará-lo.
echo.
pause >nul
