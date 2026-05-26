#!/usr/bin/env python3
"""
Deploy a Docker container from the local 'edge' directory to a remote server.

Usage:
    python deploy.py                        # uses defaults below
    python deploy.py 192.168.1.50 bob pass 9000
"""

import sys
import os
import pathlib

# ── Config ───────────────────────────────────────────────────────────────────
SERVER_IP   = sys.argv[1] if len(sys.argv) > 1 else "192.168.29.100"
SERVER_USER = sys.argv[2] if len(sys.argv) > 2 else "saikrishna"
SERVER_PASS = sys.argv[3] if len(sys.argv) > 3 else "123"
HOST_PORT   = sys.argv[4] if len(sys.argv) > 4 else "8019"
REMOTE_DIR  = f"/home/{SERVER_USER}/edge"
CONTAINER   = "edge"

# ── Auto-install paramiko if missing ─────────────────────────────────────────
try:
    import paramiko
except ImportError:
    print("[setup] paramiko not found — installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "paramiko"])
    import paramiko

# ── Helpers ───────────────────────────────────────────────────────────────────
def banner(msg):
    print(f"\n{'='*55}\n  {msg}\n{'='*55}")

def step(n, total, msg):
    print(f"\n[{n}/{total}] {msg}")

def connect():
    """Open a fresh SSH connection."""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(SERVER_IP, username=SERVER_USER, password=SERVER_PASS, timeout=10)
    return client

def run(ssh, cmd, sudo=False):
    """Run a command; raise RuntimeError on non-zero exit."""
    if sudo:
        # Write password + command to a temp shell script to avoid
        # stdin conflicts when Docker reads from stdin in detach mode.
        full_cmd = f"echo '{SERVER_PASS}' | sudo -S bash -c {repr(cmd)}"
    else:
        full_cmd = cmd
    _, stdout, stderr = ssh.exec_command(full_cmd)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode().strip()
    err = stderr.read().decode().strip()
    if out:
        print(f"      {out}")
    if exit_code != 0:
        clean_err = "\n".join(l for l in err.splitlines() if "[sudo]" not in l)
        raise RuntimeError(f"Command failed (exit {exit_code}): {clean_err or cmd}")
    return out

def run_ok(ssh, cmd, sudo=False):
    """Run a command, ignoring errors (returns True on success)."""
    try:
        run(ssh, cmd, sudo=sudo)
        return True
    except RuntimeError:
        return False

def upload_dir(sftp, local_dir, remote_dir):
    """Recursively upload a local directory via SFTP."""
    try:
        sftp.mkdir(remote_dir)
    except OSError:
        pass  # already exists
    for item in pathlib.Path(local_dir).iterdir():
        if item.name == "__pycache__":
            continue
        remote_path = f"{remote_dir}/{item.name}"
        if item.is_dir():
            upload_dir(sftp, item, remote_path)
        else:
            print(f"      upload: {item.name}")
            sftp.put(str(item), remote_path)

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    banner(f"Edge Docker Deployer\n  Target : {SERVER_USER}@{SERVER_IP}:{HOST_PORT}")

    # 1. Connect
    step(1, 5, "Connecting to remote server...")
    ssh = connect()
    print("      Connected.")

    try:
        # 2. Ensure Docker is installed and user is in docker group
        step(2, 5, "Checking Docker on remote server...")
        try:
            ver = run(ssh, "docker --version", sudo=True)
            print(f"      Found: {ver}")
        except RuntimeError:
            print("      Docker not found — installing...")
            run(ssh, "curl -fsSL https://get.docker.com | sh")
            print("      Docker installed.")

        # Add user to docker group (no-op if already in it)
        in_docker_group = run_ok(ssh, f"id -nG {SERVER_USER} | grep -w docker")
        if not in_docker_group:
            print("      Adding user to docker group...")
            run(ssh, f"usermod -aG docker {SERVER_USER}", sudo=True)
            print("      Reconnecting for group membership to take effect...")
            ssh.close()
            ssh = connect()

        # 3. Upload edge directory
        step(3, 5, "Uploading edge directory...")
        sftp = ssh.open_sftp()
        local_edge = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edge")
        upload_dir(sftp, local_edge, REMOTE_DIR)
        sftp.close()
        print(f"      Files uploaded to {REMOTE_DIR}")

        # 4. Build Docker image
        step(4, 5, "Building Docker image on remote server...")
        run(ssh, f"docker build -t {CONTAINER} {REMOTE_DIR}", sudo=True)
        print("      Image built.")

        # 5. Stop any container using the port, then start the new one
        step(5, 5, f"Starting container on port {HOST_PORT}...")
        run(ssh, f"docker ps -q --filter publish={HOST_PORT} | xargs -r docker stop", sudo=True)
        run_ok(ssh, f"docker stop {CONTAINER}", sudo=True)
        run_ok(ssh, f"docker rm   {CONTAINER}", sudo=True)

        cid = run(ssh, (
            f"docker run -d --name {CONTAINER} "
            f"--restart unless-stopped "
            f"-p {HOST_PORT}:8080 {CONTAINER}"
        ), sudo=True)
        print(f"      Container ID: {cid[:12]}")

    finally:
        ssh.close()

    print(f"\n{'='*55}")
    print(f"  Deployed successfully!")
    print(f"  Open : http://{SERVER_IP}:{HOST_PORT}")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[ERROR] {e}")
        sys.exit(1)
