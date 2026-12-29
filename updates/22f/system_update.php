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
if (empty($_SESSION['echo22f_token'])) {
    $_SESSION['echo22f_token'] = bin2hex(random_bytes(32));
}
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (!is_string($_POST['csrf'] ?? null) || !hash_equals($_SESSION['echo22f_token'], $_POST['csrf'])) {
        http_response_code(403);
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
<p>Bu sunucuya yüklenmiş MAG, DNS ve LB yamalarını kontrol eder. Değişmiş dosyalara uyumlu yamaları yeniden uygular. Hesap kısıtlamalarını değiştirmez.</p>
<p><?=htmlspecialchars(is_dir($dir.'request') ? 'Sırada. Bir dakika sonra yenileyin.' : ($status ?: 'İlk kontrol bekleniyor.'), ENT_QUOTES, 'UTF-8')?></p>
<form method="post"><input type="hidden" name="csrf" value="<?=htmlspecialchars($_SESSION['echo22f_token'], ENT_QUOTES, 'UTF-8')?>"><button>Kontrol et ve uygula</button> <a href="./echo22f_sync.php">Durumu yenile</a></form>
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
