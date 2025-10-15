#!/usr/bin/env python3
# certs_handler.py  (shortened comment header)
from __future__ import annotations
import os, sys, ssl, csv, time, logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv, find_dotenv
import paramiko
try:
    from pyVim.connect import SmartConnect, Disconnect
    from pyVmomi import vim
    PYVMOMI_AVAILABLE=True
except Exception:
    PYVMOMI_AVAILABLE=False
logger=logging.getLogger("certs_handler"); logger.setLevel(logging.DEBUG)
sh=logging.StreamHandler(sys.stdout); sh.setLevel(logging.INFO)
sh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
fh=logging.FileHandler("certs_handler.log"); fh.setLevel(logging.DEBUG)
fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(sh); logger.addHandler(fh)
def load_env(): p=find_dotenv(".env"); 
if not p: return; load_dotenv(p)
def sudo_exec(ssh,cmd,pwd): ch=ssh.get_transport().open_session(); ch.get_pty(); ch.exec_command(f"sudo -S -p '' {cmd}"); 
if pwd: ch.send(pwd+"\n"); out,err=[],[]
while True:
    if ch.recv_ready(): out.append(ch.recv(4096).decode(errors="ignore"))
    if ch.recv_stderr_ready(): err.append(ch.recv_stderr(4096).decode(errors="ignore"))
    if ch.exit_status_ready(): break; time.sleep(0.1)
return ch.recv_exit_status(),"".join(out),"".join(err)
def push(host,user,pwd,sudo_pwd,cert,remote):
    import paramiko
    r={"host":host,"ok":False,"err":None}
    ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(hostname=host,username=user,password=pwd,timeout=10)
        sudo_exec(ssh,f"mkdir -p {remote}",sudo_pwd)
        s=ssh.open_sftp(); name=os.path.basename(cert); tmp=f"/tmp/{name}"
        s.put(cert,tmp); s.close()
        sudo_exec(ssh,f"mv {tmp} {remote}{name} && chmod 644 {remote}{name}",sudo_pwd)
        sudo_exec(ssh,"update-ca-certificates || update-ca-trust extract",sudo_pwd)
        r["ok"]=True
    except Exception as e: r["err"]=str(e)
    finally: ssh.close(); return r
def main():
    load_env()
    hosts=os.getenv("CERTS_HANDLER_VMS","").split(",")
    user=os.getenv("CERTS_HANDLER_USER"); pwd=os.getenv("CERTS_HANDLER_PASSWORD"); sudo_pwd=os.getenv("CERTS_HANDLER_SUDO_PASSWORD",pwd)
    cert=os.getenv("CERTS_FILE_PATH","crud/ZscalerRootCertificate-2048-SHA256.crt")
    remote=os.getenv("REMOTE_CERTS_DIR","/usr/local/share/ca-certificates/")
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs=[ex.submit(push,h.strip(),user,pwd,sudo_pwd,cert,remote) for h in hosts if h.strip()]
        res=[f.result() for f in as_completed(futs)]
    with open("certs_handler_summary.csv","w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["host","ok","err"]); w.writeheader(); w.writerows(res)
    logger.info("Done.")
if __name__=="__main__": main()
