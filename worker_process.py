
import hashlib
import sys
import time


def process_task():

    # Simula una tarea computacional de una aplicación cloud.
    # Reducimos el tiempo de procesamiento de 0.15 a 0.05 segundos.

    end = time.monotonic() + 0.05

    while time.monotonic() < end:

        hashlib.pbkdf2_hmac(
            "sha256",
            b"cloudscale-demo",
            b"local-worker",
            1000
        )


def main():

    for command in sys.stdin:

        command = command.strip()

        if command == "STOP":
            break

        if command == "TASK":

            process_task()

            print("DONE", flush=True)


if __name__ == "__main__":
    main()
