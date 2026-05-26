#!/usr/bin/env python3
"""
Stop and remove the deployed Docker container on the remote server.

Usage:
    python kill_docker.py                        # uses defaults below
    python kill_docker.py 192.168.1.50 bob pass
"""

import sys

SERVER_IP   = sys.argv[1] if len(sys.argv) > 1 else "192.168.29.100"
SERVER_USER = sys.argv[2] if len(sys.argv) > 2 else "saikrishna"
SERVER_PASS = sys.argv[3] if len(sys.argv) > 3 else "123"
CONTAINER   = "edge"

try:
    import paramiko
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "paramiko"])
    import paramiko


def run(ssh, cmd, sudo=False):
    full_cmd = f"echo '{SERVER_PASS}' | sudo -S bash -c {repr(cmd)}" if sudo else cmd
    _, stdout, stderr = ssh.exec_command(full_cmd)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode().strip()
    if out:
        print(f"      {out}")
    return exit_code


def main():
    print(f"\n{'='*50}")
    print(f"  Killing container '{CONTAINER}' on {SERVER_IP}")
    print(f"{'='*50}")

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(SERVER_IP, username=SERVER_USER, password=SERVER_PASS, timeout=10)
    print("  Connected.\n")

    try:
        # Check if container exists
        _, stdout, _ = ssh.exec_command(
            f"echo '{SERVER_PASS}' | sudo -S bash -c {repr(f'docker ps -a --filter name=^{CONTAINER}$ --format {{{{.Names}}}}')}"
        )
        exists = stdout.read().decode().strip()

        if not exists:
            print(f"  Container '{CONTAINER}' not found — nothing to kill.")
        else:
            print(f"  [1/2] Stopping container '{CONTAINER}'...")
            run(ssh, f"docker stop {CONTAINER}", sudo=True)

            print(f"  [2/2] Removing container '{CONTAINER}'...")
            run(ssh, f"docker rm {CONTAINER}", sudo=True)

            print(f"\n  Container '{CONTAINER}' stopped and removed.")
    finally:
        ssh.close()

    print(f"{'='*50}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[ERROR] {e}")
        sys.exit(1)
