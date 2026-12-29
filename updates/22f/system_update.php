<?php
// ECHO-22F-SYNC
require_once __DIR__.'/session.php';
require_once __DIR__.'/functions.php';
if (empty($rPermissions['is_admin']) || !hasPermissions('adv','servers')) {
    http_response_code(403);
    exit;
}
header('Cache-Control: no-store');
$dir = '/var/lib/echo22f-sync/';
$read22 = function($path) { return json_decode((string)@file_get_contents($path),true); };
$base22 = $read22('/opt/echo22f-sync/version.json');
$active22 = $read22($dir.'active.json');
$installed22 = (($active22['base'] ?? '') === ($base22['ref'] ?? '-')) ? $active22 : $base22;
$notice22 = $read22($dir.'notice.json');
$latest22 = $notice22['latest'] ?? '';
$new22 = preg_match('/^[a-f0-9]{40}$/D',$latest22) && $latest22 !== ($installed22['ref'] ?? '');
$busy22 = file_exists($dir.'install-request') || file_exists($dir.'ready.json') || (@filemtime($dir.'downloading') > time()-180);
if (empty($_SESSION['echo22f_token'])) {
    $_SESSION['echo22f_token'] = bin2hex(random_bytes(32));
}
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (!is_string($_POST['csrf'] ?? null) || !hash_equals($_SESSION['echo22f_token'], $_POST['csrf'])) {
        http_response_code(403);
        exit;
    }
    if (isset($_POST['release'])) {
        $op = $_POST['release'];
        if ($busy22 || ($op !== 'check' && (!$new22 || empty($notice22['allowed']) || $op !== $latest22))) {
            http_response_code(409); exit('Sürüm değişti veya işlem devam ediyor. Sayfayı yenileyin.');
        }
        $dest = $dir.($op === 'check' ? 'check-request' : 'install-request');
        $tmp = tempnam($dir,'update-');
        if (!$tmp || file_put_contents($tmp,$op) === false || !@link($tmp,$dest)) {
            if ($tmp) @unlink($tmp);
            http_response_code(409); exit('İstek sırada veya kaydedilemedi.');
        }
        unlink($tmp);
        header('Location: ./echo22f_sync.php',true,303);
        exit;
    }
    if (isset($_POST['dnsaction'])) {
        $op = $_POST['dnsaction'];
        $name = strtolower(trim((string)($_POST['domain'] ?? '')));
        if (!in_array($op,array('add','del'),true) || strlen($name)>200 ||
            !preg_match('/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/D',$name)
            || !is_readable('/etc/echo22f-domains/approved')) {
            http_response_code(400); exit('DNS ayarını ve alan adını kontrol edin.');
        }
        $tmp=tempnam($dir,'dns-');
        if (!$tmp || file_put_contents($tmp,$op.' '.$name)===false || !@link($tmp,$dir.'domain-request')) {
            if ($tmp) @unlink($tmp);
            http_response_code(409); exit('İstek bekliyor veya kayıt yapılamadı.');
        }
        unlink($tmp);
        header('Location: ./echo22f_sync.php',true,303);
        exit;
    }
    if (!is_dir($dir.'request') && !@mkdir($dir.'request',0700)) {
        http_response_code(503);
        exit('Güncelleme kuyruğuna erişilemedi.');
    }
    header('Location: ./echo22f_sync.php', true, 303);
    exit;
}
$status = @file_get_contents($dir.'status', false, null, 0, 500);
?>
<!doctype html><html lang="tr"><meta charset="utf-8"><title>ECHO 22F System Update</title>
<style>body{background:#121c2c;color:#f1f5fb;font:17px/1.6 system-ui;margin:8vh auto;padding:24px;max-width:680px}a{color:#7acaff}button{background:#1566d3;color:white;padding:13px;border:0;border-radius:6px;cursor:pointer}</style>
<a href="./dashboard.php">← Panel</a><h1>System Update · ECHO 22F</h1>
<?php
$esc22 = function($v) { return htmlspecialchars((string)$v,ENT_QUOTES,'UTF-8'); };
$time22 = function($v) { return $v ? date('d.m.Y H:i:s',(int)$v) : '—'; };
?>
<h2>GitHub güncellemeleri</h2>
<p>Kurulu sürüm <code><?=$esc22(substr($installed22['ref'] ?? '',0,12))?></code>
 · Kurulum <?=$time22($installed22['installed'] ?? 0)?><br>
Son kontrol <?=$time22($notice22['checked'] ?? 0)?> · Her 5 dakikada bir kontrol edilir. Kurulum için onayınız gerekir.</p>
<?php if ($busy22 || file_exists($dir.'check-request')) { ?>
<p>İstek sırada veya işleniyor. Bu sayfa yenilenecek.</p>
<script>setTimeout(function(){location.reload()},8000);</script>
<?php } else { ?>
<p><?=$esc22($read22($dir.'result.json') ?? '')?></p>
<form method="post">
<input type="hidden" name="csrf" value="<?=$esc22($_SESSION['echo22f_token'])?>">
<button name="release" value="check">Şimdi kontrol et</button>
<?php if ($new22) { ?>
<p>Yeni sürüm <a href="https://github.com/memet1968konya/ECHO-STREAM-22F/commit/<?=$latest22?>" target="_blank" rel="noopener noreferrer"><?=substr($latest22,0,12)?></a></p>
<?php if (!empty($notice22['allowed'])) { ?>
<button type="submit" name="release" value="<?=$latest22?>" onclick="return confirm('Bu sürüm kurulsun mu?')">Güncellemeyi kur</button>
<?php } else { ?><p>Sistem dosyaları değişti. Ana sunucuda doğrulanmış kurucuyla --echo-update çalıştırın.</p><?php } ?>
<?php } elseif (!empty($notice22['error'])) { ?>GitHub kontrol edilemedi.
<?php } elseif ($latest22) { ?>Sürüm güncel.
<?php } else { ?>İlk kontrol bekleniyor.<?php } ?>
</form>
<?php } ?>
<hr><h2>Kurulu yamalar</h2>
<p>Bu sunucuya yüklenmiş MAG, DNS ve LB yamalarını kontrol eder. Değişmiş dosyalara uyumlu yamaları yeniden uygular. Hesap kısıtlamalarını değiştirmez.</p>
<p><?=htmlspecialchars(is_dir($dir.'request') ? 'Sırada. Bir dakika sonra yenileyin.' : ($status ?: 'İlk kontrol bekleniyor.'), ENT_QUOTES, 'UTF-8')?></p>
<form method="post"><input type="hidden" name="csrf" value="<?=htmlspecialchars($_SESSION['echo22f_token'], ENT_QUOTES, 'UTF-8')?>"><button>Kurulu yamaları yeniden uygula</button> <a href="./echo22f_sync.php">Durumu yenile</a></form>
<hr><h2 id="dns">Yayın alan adları</h2>
<?php if (is_readable('/etc/echo22f-domains/approved')) {
$dns = json_decode(file_get_contents('/opt/echo22f-sync/dns.json'),true);
$esc = function($s) { return htmlspecialchars($s,ENT_QUOTES,'UTF-8'); };
$csrf = $esc($_SESSION['echo22f_token']);
?>
<p>Korunan adresler · <?=$esc(implode(', ',$dns['hosts']))?></p>
<p>Önce DNS sağlayıcınızda alan adını <?=$esc($dns['ip'])?> adresine yönlendirin. Cloudflare kullanıyorsanız kaynak IP'yi kontrol edin. Burada yalnızca yayın sunucusu ayarlanır.</p>
<form method="post">
<input type="hidden" name="csrf" value="<?=$csrf?>">
<input style="padding:12px;width:50%" name="domain" maxlength="200" required placeholder="tv.example.org">
<button name="dnsaction" value="add">Alan adı ekle</button></form>
<?php foreach (file('/etc/echo22f-domains/names.conf', FILE_IGNORE_NEW_LINES) as $line) {
if (!preg_match('/^server_name ([a-z0-9.-]+);$/D',$line,$match)) continue; ?>
<form method="post" onsubmit="return confirm('Bu yayın adresi kaldırılsın mı?')">
<input type="hidden" name="csrf" value="<?=$csrf?>">
<input type="hidden" name="domain" value="<?=$esc($match[1])?>">
<?=$esc($match[1])?> <button name="dnsaction" value="del">Kaldır</button></form>
<?php } ?>
<p><?=$esc(file_exists($dir.'domain-request') ? 'Sırada. Bir dakika sonra durumu yenileyin.' : (string)@file_get_contents('/etc/echo22f-domains/status'))?></p>
<?php } else { ?><p>İlk yayın adresi yapılandırılmamış.</p><?php } ?>
<a href="./echo22f_sync.php">Durumu yenile</a></html>
