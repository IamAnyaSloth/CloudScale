
import atexit
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import psutil


class Engine:

    def __init__(self):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()

        self.workers = []
        self.pending_tasks = deque()

        self.demand = 0
        self.target = 80

        self.completed = 0
        self.cpu = 0.0
        self.ram = 0.0

        self.history = deque(maxlen=600)
        self.events = deque(maxlen=150)

        self.task_id = 0
        self.worker_script = str(
            Path(__file__).with_name("worker_process.py")
        )

        self.last_generation = time.monotonic()
        self.scale_up_since = None
        self.idle_since = None

        psutil.cpu_percent(interval=None)

        self.scale(1)

        self.thread = threading.Thread(
            target=self.loop,
            daemon=True
        )
        self.thread.start()

        atexit.register(self.close)

    def log(self, message):
        self.events.appendleft((
            datetime.now().isoformat(timespec="seconds"),
            message
        ))

    def read_worker(self, worker):
        try:
            for line in worker["process"].stdout:
                if line.strip() == "DONE":
                    with self.lock:
                        worker["inflight"] = max(
                            0, worker["inflight"] - 1
                        )
                        self.completed += 1
        except (OSError, ValueError):
            pass

    def start_worker(self):

        proc = subprocess.Popen(
            [sys.executable, "-u", self.worker_script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            creationflags=getattr(
                subprocess, "CREATE_NO_WINDOW", 0
            )
        )

        worker = {
            "process": proc,
            "inflight": 0,
            "pid": proc.pid
        }

        self.workers.append(worker)

        threading.Thread(
            target=self.read_worker,
            args=(worker,),
            daemon=True
        ).start()

        self.log(f"Worker iniciado: PID {proc.pid}")

    def scale(self, desired):

        desired = max(1, min(5, int(desired)))

        while len(self.workers) < desired:
            self.start_worker()

        while len(self.workers) > desired:

            worker = self.workers.pop()
            proc = worker["process"]

            try:
                if proc.poll() is None:
                    proc.stdin.write("STOP\n")
                    proc.stdin.flush()
                    proc.stdin.close()
                    proc.wait(timeout=3)

            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()

            self.log(f"Worker detenido: PID {worker['pid']}")

    def dispatch(self):

        available = [
            w for w in self.workers
            if w["process"].poll() is None
            and w["inflight"] == 0
        ]

        while self.pending_tasks and available:

            worker = available.pop(0)

            try:
                worker["process"].stdin.write("TASK\n")
                worker["process"].stdin.flush()

                worker["inflight"] = 1
                self.pending_tasks.popleft()

            except (OSError, BrokenPipeError):
                self.log(
                    f"Error enviando tarea al PID {worker['pid']}"
                )

    def loop(self):

        while not self.stop_event.wait(0.1):

            with self.lock:

                now = time.monotonic()

                self.cpu = psutil.cpu_percent(interval=None)
                self.ram = psutil.virtual_memory().percent

                # Detectar trabajadores finalizados
                dead = [
                    w for w in self.workers
                    if w["process"].poll() is not None
                ]

                for worker in dead:
                    self.workers.remove(worker)
                    self.log(
                        f"Worker finalizado: PID {worker['pid']}"
                    )

                if not self.workers:
                    self.scale(1)

                # Generar tareas cada segundo
                if now - self.last_generation >= 1:

                    for _ in range(self.demand * 12):

                        if len(self.pending_tasks) >= 300:
                            break

                        self.task_id += 1
                        self.pending_tasks.append(self.task_id)

                    self.last_generation = now

                # Distribuir tareas continuamente
                self.dispatch()

                n = len(self.workers)
                pending = len(self.pending_tasks)

                # SCALE UP:
                # Escalar si hay mas de 8 tareas por worker
                # durante al menos 2 segundos.
                if (
                    pending > n * 8
                    and self.cpu < self.target
                    and n < 5
                ):

                    if self.scale_up_since is None:
                        self.scale_up_since = now

                    elif now - self.scale_up_since >= 2:

                        self.scale(n + 1)

                        self.log(
                            f"Scale UP: {n} -> {n+1}"
                        )

                        self.scale_up_since = None
                        self.idle_since = None

                else:
                    self.scale_up_since = None

                # SCALE DOWN:
                # Reducir después de 8 segundos sin trabajo.
                in_process = sum(
                    w["inflight"] for w in self.workers
                )

                idle = (
                    self.demand == 0
                    and pending == 0
                    and in_process == 0
                )

                if idle:

                    if self.idle_since is None:
                        self.idle_since = now

                    elif (
                        now - self.idle_since >= 8
                        and len(self.workers) > 1
                    ):

                        self.scale(len(self.workers) - 1)

                        self.log("Scale DOWN: reducción automática")

                        self.idle_since = now

                else:
                    self.idle_since = None

                self.history.append({
                    "Hora": datetime.now(),
                    "CPU (%)": round(self.cpu, 1),
                    "RAM (%)": round(self.ram, 1),
                    "Instancias": len(self.workers),
                    "Cola": len(self.pending_tasks),
                    "En proceso": sum(
                        w["inflight"] for w in self.workers
                    ),
                    "Completadas": self.completed
                })

    def close(self):

        if self.stop_event.is_set():
            return

        self.stop_event.set()

        if hasattr(self, "thread") and self.thread.is_alive():
            self.thread.join(timeout=3)

        with self.lock:

            for worker in list(self.workers):

                proc = worker["process"]

                try:
                    if proc.poll() is None:
                        proc.stdin.write("STOP\n")
                        proc.stdin.flush()
                        proc.stdin.close()
                        proc.wait(timeout=3)

                except (OSError, subprocess.TimeoutExpired):
                    proc.kill()
                    proc.wait()

            self.workers.clear()
