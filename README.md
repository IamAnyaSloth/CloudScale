# CloudScale local
Desde PowerShell en esta carpeta: python -m streamlit run dashboard.py
Iniciar carga, observar cola y PID, detener carga y esperar a que se vacíe la cola y se reduzcan los procesos. El límite CPU es una protección para no agregar procesos cuando el equipo está saturado. No garantiza cinco instancias. Ctrl+C para detener el servidor. El dashboard usa tareas locales reales, no HTTP; app/main.py se conserva como API opcional independiente. No usa contenedores ni nube pública. Historial en memoria.
