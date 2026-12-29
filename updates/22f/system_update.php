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
<form method="post"><input type="hidden" name="csrf" value="<?=htmlspecialchars($_SESSION['echo22f_token'], ENT_QUOTES, 'UTF-8')?>"><button>Kontrol et ve uygula</button> <a href="./echo22f_sync.php">Durumu yenile</a></form></html>
