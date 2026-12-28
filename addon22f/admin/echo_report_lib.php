<?php
// ECHO STREAM 22F: reports use the current 22F database, never select credentials.
if (count(get_included_files()) === 1) { http_response_code(403); exit; }
function echo_r_h($v) { return htmlspecialchars((string)$v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
function echo_r_text($v) { return trim(html_entity_decode(strip_tags((string)$v), ENT_QUOTES, 'UTF-8')); }
function echo_r_month($v = '') {
    $z = new DateTimeZone(date_default_timezone_get());
    $now = new DateTimeImmutable('now', $z);
    if (!is_string($v) || !preg_match('/^20[0-9]{2}-(0[1-9]|1[0-2])$/D', $v)) $v = $now->format('Y-m');
    $start = new DateTimeImmutable($v . '-01 00:00:00', $z);
    return array($v, $start->getTimestamp(), $start->modify('+1 month')->getTimestamp());
}
function echo_r_allowed() {
    global $rPermissions, $rUserInfo;
    // Keep reports limited to the full administrator, never a reseller or restricted admin.
    return !empty($rPermissions['is_admin']) && (int)($rUserInfo['id'] ?? 0) === 1;
}
function echo_r_rows($db, $sql) {
    $r = $db->query($sql);
    if (!$r) throw new RuntimeException('Report query failed');
    $rows = array();
    while ($row = $r->fetch_assoc()) $rows[] = $row;
    $r->free();
    return $rows;
}
function echo_r_one($db, $sql) {
    $rows = echo_r_rows($db, $sql);
    return $rows[0] ?? array();
}
function echo_r_renew_pred($prefix = '') {
    // Match the exact 22F log format, not a customer's arbitrary name/notes.
    return "(". $prefix ."`type` LIKE '[<b>UserPanel</b> -> <u>Extend Line</u>]%' OR ".
        $prefix ."`type` LIKE '[<b>UserPanel</b> -> <u>Extend MAG</u>]%' OR ".
        $prefix ."`type` LIKE '[<b>UserPanel</b> -> <u>Extend Enigma</u>]%' OR ".
        $prefix ."`type` LIKE 'ECHO:ADMIN_EXTEND:%')";
}
function echo_r_summary($db, $start, $end) {
    $start=(int)$start; $end=(int)$end; $now=time(); $soon=$now+7*86400;
    $renew=echo_r_one($db, "SELECT COUNT(*) AS operations, COUNT(DISTINCT BINARY `username`) AS customers FROM reg_userlog WHERE `date` >= $start AND `date` < $end AND ".echo_r_renew_pred());
    $lines=echo_r_one($db, "SELECT COUNT(*) AS total,
      COALESCE(SUM(created_at >= $start AND created_at < $end AND is_trial=0),0) AS new_lines,
      COALESCE(SUM(exp_date >= $now AND exp_date < $soon AND enabled=1 AND admin_enabled=1 AND is_trial=0),0) AS expiring,
      COALESCE(SUM(exp_date IS NOT NULL AND exp_date>0 AND exp_date < $now AND is_trial=0),0) AS expired
      FROM users");
    return array_merge($renew,$lines);
}
function echo_r_admin_extend($db, $old, $new, $userId, $admin) {
    if (!is_array($old) || empty($old['exp_date']) || empty($new['exp_date']) ||
        !empty($new['is_trial']) || (int)$new['exp_date'] <= max((int)$old['exp_date'], time()) ||
        (int)$userId !== (int)($old['id'] ?? 0) || empty($admin['id'])) return;
    // Only extensions of existing finite non-trial lines; no payment is inferred.
    $owner=(int)$admin['id']; $name=(string)$new['username']; $at=time();
    $kind='ECHO:ADMIN_EXTEND: '.date('Y-m-d H:i',(int)$old['exp_date']).' -> '.date('Y-m-d H:i',(int)$new['exp_date']);
    try {
        $stmt=$db->prepare("INSERT INTO reg_userlog (owner,username,password,date,type) VALUES (?,?,'',?,?)");
        if (!$stmt) throw new RuntimeException('Cannot prepare renewal log');
        $stmt->bind_param('isis',$owner,$name,$at,$kind);
        if (!$stmt->execute()) throw new RuntimeException('Cannot write renewal log');
        $stmt->close();
    } catch (Throwable $e) { error_log('ECHO renewal log could not be recorded for user ID '.(int)$userId); }
}
function echo_r_tr($key) {
    global $echo_r_lang;
    static $labels=array(
      'title'=>array('Bayi ve Abonelik Raporları','Händler- und Abonnementberichte','Reseller & subscription reports'),
      'renewals'=>array('Aylık uzatmalar','Monatliche Verlängerungen','Monthly renewals'),
      'customers'=>array('Uzatan aboneler','Verlängerte Benutzer','Renewed usernames'),
      'operations'=>array('Uzatma işlemleri','Verlängerungen','Renewal events'),
      'new_lines'=>array('Yeni normal hatlar','Neue reguläre Lines','New non-trial lines'),
      'expiring'=>array('7 gün içinde bitecek','Läuft in 7 Tagen ab','Expires in 7 days'),
      'expired'=>array('Süresi dolmuş','Abgelaufen','Expired'),
      'stats'=>array('Bayi istatistikleri','Händlerstatistik','Reseller statistics'),
      'credits'=>array('Admin kredi kayıtları','Admin-Guthabenprotokoll','Admin credit log'),
      'funds'=>array('Bayi kredi kullanımı','Händler-Guthabennutzung','Reseller credit usage'),
      'activity'=>array('Üye işlem kayıtları','Mitgliederaktivität','Member activity'),
      'logins'=>array('Giriş kayıtları','Anmeldeprotokoll','Login history'),
      'due'=>array('Yaklaşan bitişler','Bevorstehende Ablaufdaten','Upcoming expirations'),
      'month'=>array('Takvim ayı','Kalendermonat','Calendar month'),
      'all'=>array('Tüm bayiler / üyeler','Alle Händler / Mitglieder','All resellers / members'),
      'search'=>array('Ara','Suchen','Search'),
      'filter'=>array('Filtrele','Filtern','Filter'),
      'date'=>array('Tarih','Datum','Date'),
      'reseller'=>array('Bayi / üye','Händler / Mitglied','Reseller / member'),
      'username'=>array('Kullanıcı','Benutzer','Username'),
      'detail'=>array('İşlem / açıklama','Aktion / Details','Action / details'),
      'amount'=>array('Kredi','Guthaben','Credits'),
      'group'=>array('Grup','Gruppe','Group'),
      'active'=>array('Aktif','Aktiv','Active'),
      'total'=>array('Toplam','Gesamt','Total'),
      'trial'=>array('Deneme','Test','Trial'),
      'unlimited'=>array('Süresiz','Unbegrenzt','Unlimited'),
      'disabled'=>array('Kapalı','Deaktiviert','Disabled'),
      'banned'=>array('Yönetici engeli','Admin-gesperrt','Admin disabled'),
      'last_login'=>array('Son giriş','Letzte Anmeldung','Last login'),
      'none'=>array('Kayıt bulunamadı.','Keine Einträge gefunden.','No records found.'),
      'limit'=>array('İlk 2000 kayıt gösteriliyor. Ayı ve filtreleri daraltın.','Die ersten 2000 Einträge werden angezeigt. Bitte Filter eingrenzen.','Showing the first 2000 records. Narrow the month and filters.'),
      'unavailable'=>array('Rapor verisi alınamadı. Kurulum uyumluluğunu kontrol edin.','Berichtsdaten nicht verfügbar. Installation prüfen.','Report data unavailable. Check installation compatibility.'),
      'note'=>array('Yalnız kayda geçmiş uzatmalar sayılır. Önceki kayıtsız işlemler, toplu/API uzatmaları veya silinmiş loglar geriye dönük hesaplanmaz.','Nur protokollierte Verlängerungen zählen. Nicht protokollierte frühere, Massen/API-Aktionen oder gelöschte Logs fehlen.','Only recorded renewals count. Earlier unlogged, bulk/API changes and deleted logs cannot be recovered.'),
      'usage_note'=>array('Bayi kullanım verileri, 22F işlem günlüğündeki eski/yeni kredi bakiyelerinden hesaplanır.','Nutzung wird aus alten/neuen Guthabenwerten im 22F-Protokoll berechnet.','Usage is calculated from before/after balances recorded in the 22F action log.'),
      'add'=>array('Bayi ekle','Händler hinzufügen','Add reseller'),
      'manage'=>array('Bayi yönetimi','Händler verwalten','Manage resellers'),
      'groups'=>array('Gruplar ve yetkiler','Gruppen und Rechte','Groups & permissions'),
      'packages'=>array('Paketler','Pakete','Packages'),
      'details'=>array('Ayrıntılar','Details','Details'),
      'refresh'=>array('Yenile','Aktualisieren','Refresh'),
      'added'=>array('Eklenen kredi','Gutgeschrieben','Credits added'),
      'removed'=>array('Çıkarılan kredi','Abgezogen','Credits removed'),
      'used'=>array('Kullanılan kredi','Verbraucht','Credits used'),
      'balance'=>array('İşlem sonrası bakiye','Guthaben danach','Balance after'),
      'records'=>array('Kayıt sayısı','Einträge','Records'),
      'members'=>array('Benzersiz üyeler','Eindeutige Mitglieder','Distinct members'),
      'ips'=>array('Farklı IP adresleri','Eindeutige IP-Adressen','Distinct IP addresses'),
      'shown'=>array('Gösterilen kayıtların özeti','Übersicht der angezeigten Einträge','Summary of displayed records'),
      'chart'=>array('Günlük hareket','Tägliche Aktivität','Daily activity'),
      'actor'=>array('Yapan','Ausgeführt von','Actor'),
      'owner'=>array('Sahip','Inhaber','Owner')
    );
    $index = $echo_r_lang==='tr'?0:($echo_r_lang==='de'?1:2);
    return isset($labels[$key])?$labels[$key][$index]:$key;
}
function echo_r_language($user,$settings) {
    $candidate=strtolower((string)(!empty($user['default_lang'])?$user['default_lang']:($settings['language'] ?? 'en')));
    if (preg_match('/^(tr|turk|türk)/u',$candidate)) return 'tr';
    if (preg_match('/^(de|ger)/',$candidate)) return 'de';
    return 'en';
}
function echo_r_disp_date($value) { return (int)$value>0?date('d.m.Y H:i',(int)$value):'—'; }
function echo_r_csv_value($value) {
    $s=(string)$value;
    // Spreadsheet import formula-injection defense.
    return preg_match('/^[\s\x00-\x1f]*[=+@-]/u',$s)?"'".$s:$s;
}
