import streamlit as st
import pandas as pd
import plotly.express as px
from engine import Engine

st.set_page_config(page_title="CloudScale", page_icon="☁️", layout="wide")

@st.cache_resource
def get_engine():
    return Engine()

e = get_engine()
st.title("☁️ CloudScale | Cloud Operations")
st.caption("Monitoreo real · Escalamiento local de procesos Python")

with st.sidebar:
    st.header("Control de demanda")
    groups = st.slider("Generadores de carga (grupos de 12 tareas/s)", 1, 3, 1)
    if st.button("Iniciar carga", use_container_width=True):
        with e.lock:
            e.demand = groups
        st.success("Carga iniciada")
    if st.button("Detener carga", use_container_width=True):
        with e.lock:
            e.demand = 0
        st.info("Carga detenida; se procesará la cola restante")

    st.header("Política de escalamiento")
    target = st.slider("Límite CPU del equipo para aumentar instancias (%)", 30, 90, 80)
    if st.button("Aplicar política", use_container_width=True):
        with e.lock:
            e.target = target
        st.success(f"Política aplicada: {target}%")
    st.caption("De 1 a 5 procesos. Escala por cola pendiente si la CPU está debajo del límite. Reduce tras 8 segundos sin tareas.")

@st.fragment(run_every=2)
def monitor():
    with e.lock:
        cpu, ram = e.cpu, e.ram
        pending, demand, target = len(e.pending_tasks), e.demand, e.target
        workers = [
            {"Instancia": f"Worker {i+1}", "PID": w["pid"],
             "Tareas en proceso": w["inflight"],
             "Estado": "Activo" if w["process"].poll() is None else "Detenido"}
            for i, w in enumerate(e.workers)
        ]
        history = list(e.history)
        events = list(e.events)
        completed = e.completed
        in_process = sum(w["inflight"] for w in e.workers)

    a, b, c, d = st.columns(4)
    a.metric("CPU del equipo", f"{cpu:.1f}%")
    b.metric("RAM", f"{ram:.1f}%")
    c.metric("Instancias activas", f"{len(workers)} / 5")
    d.metric("Tareas pendientes", pending)

    st.caption(
        f"Grupos de carga: {demand} · En proceso: {in_process} · "
        f"Tareas completadas: {completed} · Límite CPU: {target}%"
    )
    if cpu >= target:
        st.warning("CPU elevada: se pausa el aumento de instancias.")
    else:
        st.success("Motor de escalamiento operativo")

    if history:
        df = pd.DataFrame(history)
        left, right = st.columns(2)
        with left:
            st.plotly_chart(
                px.line(df, x="Hora", y=["CPU (%)", "RAM (%)"], title="Consumo real (%)"),
                use_container_width=True
            )
        with right:
            # Ejes separados para que la cola no aplaste visualmente el número de workers.
            fig = px.line(df, x="Hora", y="Instancias", title="Instancias activas")
            fig.update_traces(name="Instancias")
            fig2 = px.line(df, x="Hora", y="Cola", title="Tareas pendientes")
            st.plotly_chart(fig, use_container_width=True)
            st.plotly_chart(fig2, use_container_width=True)
        st.download_button(
            "Descargar historial CSV",
            df.to_csv(index=False).encode("utf-8-sig"),
            "cloudscale_metricas.csv",
            "text/csv"
        )

    st.subheader("Instancias de procesamiento")
    st.dataframe(pd.DataFrame(workers), use_container_width=True)
    st.subheader("Eventos del escalador")
    st.dataframe(pd.DataFrame(events, columns=["Hora", "Evento"]), use_container_width=True)

monitor()
