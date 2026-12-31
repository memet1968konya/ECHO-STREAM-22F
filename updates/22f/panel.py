"""ECHO 22F MAIN. Default mode only checks compatibility."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path('/home/xtreamcodes/iptv_xtream_codes')


def mag(source):
    lines = source.splitlines(True)
    rows = [i for i, line in enumerate(lines) if i and 'edit_mag' in lines[i-1]
            and ('mdi-pencil' in line or 'Düzenle' in line)
            and '<a ' in line and ('user.php?id=' in line or 'mag.php?id=' in line)]
    if len(rows) != 1:
        raise ValueError('MAG edit link not unique')
    i = rows[0]
    link = """<a class="btn btn-warning btn-xs" style="position:relative;z-index:1;pointer-events:auto;color:#111;font-weight:bold" href="./user.php?id='.intval($rRow["id"]).'&amp;mag=1">Düzenle</a>"""
    lines[i], count = re.subn(r'<a [^>]*href="\./(?:user|mag)\.php\?id=.*?</a>', lambda _: link, lines[i])
    if count != 1:
        raise ValueError('Unknown MAG button')
    return ''.join(lines)


def manual_country(source):
    """Only submit a country when the administrator explicitly opts in."""
    tag = 'ECHO-COUNTRY-MANUAL'
    if tag in source:
        if source.count(tag) != 1 or 'name="echo_country_change"' not in source:
            raise ValueError('Incomplete country patch')
        return country_all_option(source)
    submit = 'if (isset($_POST["submit_user"])) {'
    field = '<select name="forced_country" id="forced_country"'
    if (source.count(submit) != 1 or source.count(field) != 1
            or '$rArray = getUser($_POST["edit"])' not in source
            or '"forced_country" => ""' not in source
            or '$rArray[$rKey] = $rValue;' not in source):
        raise ValueError('Unknown user form')
    guard = r'''
    // ECHO-COUNTRY-MANUAL
    if (($_POST["echo_country_change"] ?? "") !== "1" || !isset($_POST["forced_country"])) {
        unset($_POST["forced_country"]);
    } elseif (!is_string($_POST["forced_country"]) ||
              !preg_match('/\A(?:[A-Z]{2}|A[12]|O1|ALL)?\z/', $_POST["forced_country"])) {
        http_response_code(400);
        exit("Invalid country");
    }
    unset($_POST["echo_country_change"]);
'''
    toggle = '''<label><input type="checkbox" name="echo_country_change" value="1" autocomplete="off"
            onchange="document.getElementById('forced_country').disabled=!this.checked"> Ülkeyi değiştir / Change country</label><br>
        '''
    source = source.replace(submit, submit + guard)
    source = source.replace(field, toggle + field + ' disabled autocomplete="off"')
    return country_all_option(source, fresh=True)


def country_all_option(source, fresh=False):
    """Upgrade the original selected-only fallback on existing forms too."""
    old = '''<?php if (($rUser["forced_country"] ?? "") === "ALL" && !in_array("ALL", array_column($rCountries, "id"), true)) { ?>
        <option value="ALL" selected>ALL</option><?php } ?>'''
    new = '''<?php /* ECHO-ALL-OPTION */ if (!in_array("ALL", array_column($rCountries, "id"), true)) { ?>
        <option value="ALL"<?php if (($rUser["forced_country"] ?? "") === "ALL") { echo " selected"; } ?>>Tüm ülkeler / All countries (ALL)</option><?php } ?>'''
    field = '<select name="forced_country" id="forced_country"'
    if source.count(field) != 1:
        raise ValueError('Unknown country selector')
    start = source.index(field)
    end = source.index('</select>', start)
    menu = source[start:end]
    if fresh:
        return source[:end] + new + source[end:]
    if menu.count(new) == 1 and old not in menu:
        return source
    if menu.count(old) != 1 or 'ECHO-ALL-OPTION' in menu:
        raise ValueError('Unknown ALL option')
    return source[:start] + menu.replace(old, new) + source[end:]


def clean_js(source):
    start = '<!-- ECHO-MAG-EDIT-FINAL -->'
    end = '<!-- ECHO-MAG-EDIT-FINAL-END -->'
    if start not in source and end not in source:
        return source
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError('Unexpected MAG script markers')
    a = source.index(start)
    b = source.index(end, a) + len(end)
    return source[:a] + source[b:]


def nginx(source, ip, hosts):
    ip = str(ipaddress.IPv4Address(ip))
    panel = 'listen '+ip+':80;'
    default = 'listen '+ip+':80 default_server;'
    marker = '# ECHO-IBO-DIRECT'
    if '# ECHO-PANEL-PATH' not in source or '# ECHO-IPTV-80' not in source:
        raise ValueError('Missing panel routing')
    if marker not in source:
        anchor = 'listen 80; listen 8080;'
        if source.count(panel) != 1 or source.count(anchor) != 1:
            raise ValueError('Unknown listen configuration')
        source = source.replace(panel, default).replace(anchor, marker+'\n        '+panel+'\n        server_name '+' '.join(hosts)+';\n        '+anchor)
    if source.count(default) != 1 or source.count(marker) != 1:
        raise ValueError('Panel listener mismatch')
    pattern = re.escape(marker)+r'\s+'+re.escape(panel)+r'\s+server_name\s+([^;]+);'
    match = re.search(pattern, source)
    if not match or not set(match[1].split()).issubset(hosts):
        raise ValueError('Keep all current domains and verify main IP')
    return source[:match.start(1)]+' '.join(hosts)+source[match.end(1):]


def route(source, hosts):
    for tag in ('ECHO-TR2023-API', 'ECHO-TR2023-V2', 'ECHO-DNS-22F'):
        if '// '+tag not in source:
            continue
        source, count = re.subn(r'(?ms)^    // '+tag+r'\r?\n.*?^    // '+tag+r'-END\r?\n', '', source)
        if count != 1:
            raise ValueError('Unknown API marker')
    start = source.index('function ekRoute($rUser) {')
    anchor = '    $rRelays = ekRoads()["relays"] ?? Array();'
    pos = source.index(anchor, start) + len(anchor)
    cls = re.search(r'\$rServers\s*=\s*&([a-zA-Z0-9_]+)::\$StreamingServers;', source[pos:])
    if not cls or 'if ((!$rRelays)' not in source[pos:pos+180]:
        raise ValueError('Unsupported ekRoute version')
    code = '''
    // ECHO-DNS-22F
    if (defined("SERVER_ID") && intval(SERVER_ID) === 1 && PHP_SAPI !== "cli"
        && is_array($rUser) && !empty($rUser["id"]) && empty($rUser["isp_violate"])
        && empty($rRelays) && basename($_SERVER["SCRIPT_FILENAME"] ?? "") === "player_api.php") {
        $echoPort = intval($_SERVER["SERVER_PORT"] ?? 0);
        $echoHost = strtolower($_SERVER["HTTP_HOST"] ?? "");
        $echoDomain = explode(":", $echoHost)[0];
        if (in_array($echoDomain, array(HOSTS), true)
            && in_array($echoPort, array(80, 8080), true)
            && ($echoHost === $echoDomain || $echoHost === $echoDomain.":".$echoPort)) {
            $rServers = &CLASSNAME::$StreamingServers;
            if (isset($rServers[SERVER_ID])) {
                $rSelf = &$rServers[SERVER_ID];
                $rSelf["domain_name"] = $echoDomain;
                $rSelf["http_broadcast_port"] = (string)$echoPort;
                $rSelf["server_protocol"] = "http";
                $rSelf["request_port"] = $echoPort;
                $rSelf["site_url"] = "http://".$echoDomain.":".$echoPort."/";
                $_SERVER["HTTP_HOST"] = $echoDomain.":".$echoPort;
            }
        }
    }
    // ECHO-DNS-22F-END'''
    return source[:pos]+code.replace('CLASSNAME', cls[1]).replace('HOSTS', ', '.join('"'+h+'"' for h in hosts))+source[pos:]


def plan(root, ip, hosts, dns_only=False):
    funcs = {} if dns_only else {'admin/table_search.php': mag, 'admin/mags.php': clean_js}
    if ip or hosts:
        if not ip or not hosts or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+', h) for h in hosts):
            raise ValueError('Use --ip and --hosts with lowercase DNS names')
        funcs['wwwdir/includes/ek_yol.php'] = lambda s: route(s, hosts)
        funcs['nginx/conf/nginx.conf'] = lambda s: nginx(s, ip, hosts)
    result = {}
    for name, transform in funcs.items():
        p = root/name
        if p.resolve() != p or not p.is_file():
            raise ValueError(name)
        old = p.read_bytes()
        new = transform(old.decode()).encode()
        if old != new:
            result[p] = (old, new)
    return result


def install(changes):
    backup = Path(tempfile.mkdtemp(prefix='echo22f-', dir='/root'))
    print('Backup', backup)
    binary = ROOT/'nginx/sbin/nginx'
    conf = ROOT/'nginx/conf/nginx.conf'
    pending, applied = {}, []
    try:
        for p, (old, new) in changes.items():
            shutil.copy2(p, backup/p.name)
            # Nginx resolves relative includes against the directory of -c.
            directory = conf.parent if p == conf else ROOT
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as t:
                pending[p] = Path(t.name)
                t.write(new)
            if p.suffix == '.php':
                subprocess.run([ROOT/'php/bin/php','-n','-l'], input=new, check=True,
                               user='xtreamcodes', group='xtreamcodes', extra_groups=[], cwd='/')
            else:
                subprocess.run([binary, '-t','-c', pending[p]], check=True)
        for p, tmp in pending.items():
            if p.read_bytes() != changes[p][0]:
                raise RuntimeError('File changed: '+p.name)
            st = p.stat()
            os.chown(tmp, st.st_uid, st.st_gid)
            shutil.copymode(p, tmp)
            os.replace(tmp, p)
            applied.append(p)
        if conf in applied:
            subprocess.run([binary,'-s','reload','-c',conf],check=True)
    except BaseException:
        for p in reversed(applied):
            shutil.copyfile(backup/p.name,p)
        if conf in applied:
            subprocess.run([binary,'-s','reload','-c',conf],check=False)
        raise
    finally:
        for tmp in pending.values():
            tmp.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ip')
    parser.add_argument('--hosts',nargs='+')
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    changes = plan(ROOT,args.ip,args.hosts)
    print('Changes:', *changes)
    if args.apply and changes:
        install(changes)
