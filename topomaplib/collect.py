#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from .platforms import COMMANDS, INVALID_RE, PAGING_CMD, SUPPORTED, detect_platform, prompt_to_host

# pager handler
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_MORE_RE = re.compile(r"--More--, next page: Space, next line: Return key, quit: Control-c|"
                      r"--More-- \(q = quit\)|Press <SPACE> to continue or <Q> to quit:|"
                      r" ?-+\s*More\s*-+ ?|--More--")


def send_paged(conn, cmd, timeout):
    prompt_re = re.compile(r"(?m)^" + re.escape(conn.base_prompt) + r"[#>]\s*$")
    conn.clear_buffer()
    conn.write_channel(cmd + conn.RETURN)
    buf, end = "", time.time() + timeout
    hard = time.time() + timeout * 10
    while True:
        if time.time() > hard:
            raise TimeoutError(f"still printing after {int(timeout) * 10}s (paged read)")
        chunk = conn.read_channel()
        if chunk:
            buf += _ANSI_RE.sub("", chunk)
            if _MORE_RE.search(buf[-200:]):
                buf = _MORE_RE.sub("", buf)
                conn.write_channel(" ")
                end = time.time() + timeout
                continue
            if prompt_re.search(buf[-300:]):
                break
        elif time.time() > end:
            raise TimeoutError(f"no prompt after {timeout}s (paged read)")
        else:
            time.sleep(0.05)
    buf = re.sub(r"(?:\x08 \x08)+", "", buf)
    buf = re.sub(r"\x08+ *\x08*", "", buf.replace("\r", ""))
    lines = buf.split("\n")
    if lines and cmd.strip() in lines[0]:
        lines = lines[1:]
    while lines and (not lines[-1].strip() or prompt_re.match(lines[-1])):
        lines.pop()
    return "\n".join(lines)


def _read_quiet(conn, cmd, limit, quiet=2.0):
    conn.write_channel(cmd + "\n")
    buf, start = "", time.time()
    last, pages = start, 0
    while time.time() - start < limit:
        chunk = conn.read_channel()
        if chunk:
            buf += chunk
            last = time.time()
            if _MORE_RE.search(buf[-200:]):
                if pages >= 30:
                    break
                pages += 1
                buf = buf[:-200] + _MORE_RE.sub("", buf[-200:])
                conn.write_channel(" ")
        elif len(buf.split(cmd, 1)[-1].strip()) > 40 and time.time() - last > quiet:
            break
        else:
            time.sleep(0.1)
    return _ANSI_RE.sub("", buf)


def _settle(conn, limit, quiet=1.0):
    buf, start = "", time.time()
    last = nudge = start
    while time.time() - start < limit:
        chunk = conn.read_channel()
        if chunk:
            buf += chunk
            last = time.time()
        elif buf.strip() and time.time() - last > quiet:
            break
        else:
            if not buf.strip() and time.time() - nudge > 5:
                conn.write_channel("\n")
                nudge = time.time()
            time.sleep(0.1)
    return _ANSI_RE.sub("", buf)


_DENIED_RE = re.compile(r"authori[sz]ation (?:denied|failed)|not authori[sz]ed|permission denied", re.I)


class CommandDenied(Exception):
    pass


class NoPrompt(Exception):
    pass


def _ssh_state(conn):
    try:
        ch = conn.remote_conn
        tr = ch.get_transport()
        gone = ch.closed or ch.eof_received or not tr.is_active()
        ver = (tr.remote_version or "").replace("SSH-2.0-", "")
        return ("the switch closed the session" if gone else "the session stayed open but silent") + \
               (f", SSH server {ver}" if ver else "")
    except Exception:
        return "session state unknown"


# ssh handler
class Collector:
    def __init__(self, creds, out_dir, timeout=20, cmd_timeout=120, verbose=False, debug=False):
        self.creds, self.out_dir, self.timeout, self.cmd_timeout, self.verbose = creds, out_dir, timeout, cmd_timeout, verbose
        self.debug = debug
        self.lock = threading.Lock()
        self.auth_fails = {}
        self.prompt_wait = max(60, timeout * 3)

    def log(self, msg):
        with self.lock:
            print(msg, flush=True)

    def _auth_result(self, user, ok):
        with self.lock:
            if ok:
                self.auth_fails[user] = 0
                return False
            self.auth_fails[user] = self.auth_fails.get(user, 0) + 1
            return self.auth_fails[user] == 3

    def _dbg(self, ip):
        if not self.debug:
            return {}
        os.makedirs(os.path.join(self.out_dir, "debug"), exist_ok=True)
        return {"session_log": os.path.join(self.out_dir, "debug", f"{ip}.log"),
                "session_log_file_mode": "append"}

    def _open(self, ip, user, pw, secret, t):
        from netmiko import ConnectHandler
        try:
            conn = ConnectHandler(device_type="terminal_server", host=ip, username=user, password=pw,
                                  secret=secret or "", conn_timeout=t, auth_timeout=t, banner_timeout=t,
                                  fast_cli=False, **self._dbg(ip))
        except Exception as e:
            if isinstance(e, (ConnectionError, EOFError)) or "channel closed" in str(e).lower():
                raise NoPrompt(f"the switch closed the connection during login ({type(e).__name__})") from None
            raise
        try:
            began = time.time()
            try:
                got = _settle(conn, self.prompt_wait).strip()
            except OSError:
                got = ""
            if not got:
                raise NoPrompt(f"logged in, but the switch gave no prompt for {round(time.time() - began)}s "
                               f"({_ssh_state(conn)}) - check 'show who' on it for stuck SSH sessions")
        except Exception:
            self._hangup(conn)
            raise
        return conn

    def _hangup(self, conn):
        try:
            if type(conn).__name__.startswith("TerminalServer"):
                conn.write_channel("exit\n")
                time.sleep(0.3)
        except Exception:
            pass
        try:
            conn.disconnect()
        except Exception:
            pass

    def _identify(self, conn):
        text = ""
        for cmd in ("show version", "show sys-info"):
            text += _read_quiet(conn, cmd, 30)
            plat = detect_platform(text)
            if plat:
                return plat
            if _DENIED_RE.search(text):
                raise CommandDenied(f"logged in, but this account is not authorized to run '{cmd}' on this device")
        return None

    def collect(self, ip, plat_hint=None, name_hint=""):
        from netmiko import ConnectHandler, redispatch
        meta = {"ip": ip, "platform": plat_hint, "name_hint": name_hint, "status": "failed", "error": "",
                "collected_at": dt.datetime.now().isoformat(timespec="seconds")}
        raw = {}
        with self.lock:
            attempts = [c for c in self.creds if self.auth_fails.get(c[0], 0) < 3]
        if not attempts:
            meta["error"] = "skipped - this account kept being rejected, so it wasn't tried here (avoiding a lockout)"
            self.save_raw(meta, raw)
            return meta, raw
        timeouts = 0
        redetected = silent = False
        while attempts:
            user, pw, secret = attempts.pop(0)
            conn = None

            def close():
                nonlocal conn
                if conn is not None:
                    self._hangup(conn)
                    conn = None

            try:
                t = self.timeout * (1 + timeouts)
                conn = self._open(ip, user, pw, secret, t)
                self._auth_result(user, True)
                plat = plat_hint or self._identify(conn)
                if plat not in SUPPORTED:
                    close()
                    if plat:
                        meta["error"] = f"unsupported platform ({plat})"
                        break
                    meta["error"] = "could not identify a supported platform"
                    if not redetected:
                        redetected = True
                        self.log(f"  .. {name_hint or ip} ({ip}): could not identify the platform, retrying once in 10s")
                        time.sleep(10)
                        attempts.insert(0, (user, pw, secret))
                        continue
                    break
                meta["platform"] = plat_hint = plat
                extra = self._dbg(ip)

                def connect():
                    return ConnectHandler(device_type=plat, host=ip, username=user, password=pw, secret=secret or "",
                                          conn_timeout=t, auth_timeout=t, banner_timeout=t, fast_cli=False, **extra)

                try:
                    conn.write_channel(conn.RETURN)
                    time.sleep(0.5)
                    redispatch(conn, device_type=plat)
                except Exception as e:
                    self.log(f"  .. {name_hint or ip} ({ip}): could not reuse the login session "
                             f"({type(e).__name__}), opening a new one")
                    close()
                    conn = connect()

                paged = False

                def check_paging():
                    nonlocal paged
                    if plat not in PAGING_CMD:
                        return
                    try:
                        r = conn.send_command(PAGING_CMD[plat], read_timeout=30)
                    except Exception:
                        r = "syntax error"
                    if INVALID_RE.search(r) or "unknown argument" in r or re.search(r"not allowed|denied", r, re.I):
                        if not paged:
                            self.log(f"  .. {name_hint or ip} ({ip}): this login can't turn off paging, "
                                     f"answering --More-- prompts instead")
                        paged = True

                def send(cmd):
                    if paged:
                        return send_paged(conn, cmd, self.cmd_timeout)
                    return conn.send_command(cmd, read_timeout=self.cmd_timeout)

                def run(cmd):
                    nonlocal conn, paged
                    try:
                        return send(cmd)
                    except Exception as e:
                        first_err = e
                    if not paged and "timeout" in type(first_err).__name__.lower():
                        paged = True
                        self.log(f"  .. {name_hint or ip} ({ip}): '{cmd}' timed out, reconnecting and retrying "
                                 f"while answering pager prompts")
                    else:
                        self.log(f"  .. {name_hint or ip} ({ip}): '{cmd}' failed, reconnecting and retrying once")
                    try:
                        conn.disconnect()
                    except Exception:
                        pass
                    try:
                        conn = connect()
                        check_paging()
                        return send(cmd)
                    except Exception as e:
                        err = " ".join(ln.strip() for ln in str(e or first_err).splitlines() if ln.strip())
                        self.log(f"  !! {name_hint or ip} ({ip}): '{cmd}' failed again: {err[:120]}")
                        return f"% topomap: command failed: {cmd}: {type(e).__name__}: {err[:300]}"

                check_paging()
                try:
                    if secret and not conn.check_enable_mode():
                        conn.enable()
                except Exception:
                    pass
                meta["prompt"] = conn.find_prompt()
                meta["hostname"] = prompt_to_host(meta["prompt"])
                for key, cmds in COMMANDS[plat]:
                    for cmd in ([cmds] if isinstance(cmds, str) else cmds):
                        out = run(cmd)
                        raw[key] = out
                        if not INVALID_RE.search(out[:400]):
                            break
                if plat == "extreme_nos":
                    rbs = re.findall(r"(?m)^\s*(\d+)\s+>?(?:[0-9A-Fa-f]{2}:){7}[0-9A-Fa-f]{2}", raw.get("vcs", ""))
                    have = set(re.findall(r"Rbridge-id:\s*(\d+)", raw.get("isl", "")))
                    for rb in rbs:
                        if rb in have:
                            continue
                        out = run(f"show fabric isl rbridge-id {rb}")
                        if not INVALID_RE.search(out[:400]):
                            raw["isl"] = (raw.get("isl") or "") + "\n" + out
                meta["status"], meta["error"] = "ok", ""
                self._auth_result(user, True)
                break
            except Exception as e:
                lines = [ln.strip() for ln in str(e).splitlines() if ln.strip()]
                meta["error"] = f"{type(e).__name__}: {' '.join(lines)[:300] if lines else 'no details'}"
                raw = {}
                close()
                name = type(e).__name__.lower()
                if isinstance(e, NoPrompt):
                    if silent:
                        break
                    silent = True
                    self.log(f"  .. {name_hint or ip} ({ip}): logged in but no prompt, one more try in 30s")
                    time.sleep(30)
                    attempts.insert(0, (user, pw, secret))
                    continue
                if ("timeout" in name or "ssh" in name) and timeouts < 2:
                    timeouts += 1
                    self.log(f"  .. {name_hint or ip} ({ip}): {type(e).__name__}, retry {timeouts}/2 in {10 * timeouts}s")
                    time.sleep(10 * timeouts)
                    attempts.insert(0, (user, pw, secret))
                    continue
                if "auth" in name:
                    if self._auth_result(user, False):
                        self.log(f"  !! {user}: rejected by 3 switches with no success in between - not trying this "
                                 f"account on further switches (avoiding a lockout)")
                else:
                    break
            finally:
                close()
        self.save_raw(meta, raw)
        return meta, raw

    def save_raw(self, meta, raw):
        name = prompt_to_host(meta.get("prompt", "")) or meta.get("name_hint") or meta["ip"]
        d = os.path.join(self.out_dir, "raw", re.sub(r"[^\w.\-]", "_", f"{name}_{meta['ip']}"))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "meta.json"), "w") as fh:
            json.dump(meta, fh, indent=2)
        for k, v in raw.items():
            with open(os.path.join(d, f"{k}.txt"), "w", encoding="utf-8") as fh:
                fh.write(v or "")


# raw file loader
def load_raw_dir(raw_dir):
    out = []
    for name in sorted(os.listdir(raw_dir)):
        d = os.path.join(raw_dir, name)
        if not os.path.isdir(d):
            continue
        meta = {"ip": "", "status": "ok"}
        mp = os.path.join(d, "meta.json")
        if os.path.exists(mp):
            with open(mp) as fh:
                meta.update(json.load(fh))
        raw = {}
        for fn in os.listdir(d):
            if fn.endswith(".txt"):
                with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as fh:
                    raw[fn[:-4]] = fh.read()
        if not meta.get("hostname") and not meta.get("prompt"):
            meta["hostname"] = name.split("_")[0]
        out.append((meta, raw))
    return out
