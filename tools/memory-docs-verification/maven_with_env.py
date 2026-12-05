#!/usr/bin/env python3
"""Run Maven with the current environment's HTTP proxy, if one is configured.

Some cloud runners provide a different proxy for each command session. The
settings must therefore be generated in the same process session as Maven.
Credentials, if present, are kept in a private temporary file and then removed.
"""

import os
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("usage: maven_with_env.py MAVEN_EXECUTABLE [MAVEN_ARGUMENT ...]")
    command = sys.argv[1:]
    environment = os.environ.copy()
    proxies = urllib.request.getproxies()
    proxy_url = proxies.get("https") or proxies.get("http")
    if not proxy_url:
        return subprocess.call(command, env=environment)
    url = urllib.parse.urlsplit(proxy_url)
    if url.scheme not in {"http", "https"} or not url.hostname:
        raise SystemExit("Unsupported proxy scheme; configure Maven settings explicitly")
    root = ET.Element("settings", xmlns="http://maven.apache.org/SETTINGS/1.2.0")
    proxy = ET.SubElement(ET.SubElement(root, "proxies"), "proxy")
    values = {"id": "environment-proxy", "active": "true", "protocol": url.scheme,
              "host": url.hostname, "port": str(url.port or (443 if url.scheme == "https" else 80))}
    if url.username:
        values["username"] = urllib.parse.unquote(url.username)
    if url.password:
        values["password"] = urllib.parse.unquote(url.password)
    no_proxy = proxies.get("no", "")
    if no_proxy:
        values["nonProxyHosts"] = "|".join(item.strip().lstrip(".") for item in no_proxy.split(","))
    for key, value in values.items():
        ET.SubElement(proxy, key).text = value
    system_trust = Path("/etc/ssl/certs/java/cacerts")
    if system_trust.exists() and "javax.net.ssl.trustStore=" not in environment.get("MAVEN_OPTS", ""):
        environment["MAVEN_OPTS"] = (environment.get("MAVEN_OPTS", "")
                                     + f" -Djavax.net.ssl.trustStore={system_trust}").strip()
    with tempfile.TemporaryDirectory(prefix="memory-verification-maven-") as directory:
        settings = Path(directory) / "settings.xml"
        ET.ElementTree(root).write(settings, encoding="utf-8", xml_declaration=True)
        settings.chmod(0o600)
        return subprocess.call([command[0], "-s", str(settings), *command[1:]], env=environment)


if __name__ == "__main__":
    raise SystemExit(main())
