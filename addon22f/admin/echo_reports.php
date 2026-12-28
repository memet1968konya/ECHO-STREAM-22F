<?php
include __DIR__.'/session.php';
include __DIR__.'/functions.php';
require_once __DIR__.'/echo_report_lib.php';
if (!echo_r_allowed()) { http_response_code(403); exit; }
$echo_r_lang=echo_r_language($rUserInfo,$rAdminSettings);
$tabs=array('renewals','stats','credits','funds','activity','logins','due');
$tab=is_string($_GET['tab'] ?? null) && in_array($_GET['tab'],$tabs,true)?$_GET['tab']:'renewals';
$monthArg=is_string($_GET['month'] ?? null)?$_GET['month']:'';
list($month,$start,$end)=echo_r_month($monthArg);
$member=max(0,(int)($_GET['member'] ?? 0));
$q=is_string($_GET['q'] ?? null)?substr(trim($_GET['q']),0,120):'';
$now=time(); $soon=$now+7*86400;
$filter=function($fields) use ($db,$q) {
    if ($q==='') return '';
    $value='CONVERT(0x'.bin2hex($q).' USING utf8mb4)';
    $tests=array();
    foreach($fields as $field) $tests[]="LOCATE($value,COALESCE(CAST($field AS CHAR),'')) > 0";
    return ' AND ('.implode(' OR ',$tests).')';
};
$rows=array(); $members=array(); $columns=array(); $summary=array(); $error=false; $limited=false; $daily=array();
try {
    $members=echo_r_rows($db,"SELECT id,username FROM reg_users ORDER BY username,id");
    if($tab==='stats') {
        $columns=array('id','reseller','group','owner','total','active','expired','trial','unlimited','disabled','banned','amount','last_login');
        $rows=echo_r_rows($db,"SELECT r.id,r.username AS reseller,g.group_name AS `group`,o.username AS owner,
            COALESCE(s.total,0) AS total,COALESCE(s.active,0) AS active,COALESCE(s.expired,0) AS expired,
            COALESCE(s.trial,0) AS trial,COALESCE(s.unlimited,0) AS unlimited,COALESCE(s.disabled,0) AS disabled,
            COALESCE(s.banned,0) AS banned,r.credits AS amount,r.last_login
            FROM reg_users r LEFT JOIN member_groups g ON g.group_id=r.member_group_id
            LEFT JOIN reg_users o ON o.id=r.owner_id
            LEFT JOIN (SELECT member_id,COUNT(*) AS total,
            SUM(enabled=1 AND admin_enabled=1 AND (exp_date IS NULL OR exp_date=0 OR exp_date >= $now)) AS active,
            SUM(exp_date IS NOT NULL AND exp_date>0 AND exp_date<$now) AS expired,
            SUM(is_trial=1) AS trial,SUM(exp_date IS NULL OR exp_date=0) AS unlimited,
            SUM(enabled=0) AS disabled,SUM(admin_enabled=0) AS banned FROM users GROUP BY member_id) s ON s.member_id=r.id
            WHERE 1=1".($member?" AND r.id=$member":"").$filter(array('r.username','g.group_name','o.username'))." ORDER BY r.username LIMIT 2001");
    } elseif ($tab==='credits') {
        $columns=array('id','actor','reseller','amount','detail','date');
        $rows=echo_r_rows($db,"SELECT c.id,a.username AS actor,t.username AS reseller,c.amount,c.reason AS detail,c.date
            FROM credits_log c LEFT JOIN reg_users a ON a.id=c.admin_id LEFT JOIN reg_users t ON t.id=c.target_id
            WHERE c.date >= $start AND c.date < $end".($member?" AND c.target_id=$member":"").
            $filter(array('a.username','t.username','c.reason','c.amount'))." ORDER BY c.date DESC,c.id DESC LIMIT 2001");
    } elseif($tab==='logins') {
        $columns=array('id','reseller','IP','date');
        // Raw login payloads can contain credentials. Never select or export the data field.
        $rows=echo_r_rows($db,"SELECT l.id,r.username AS reseller,l.login_ip AS IP,l.date
            FROM login_logs l LEFT JOIN reg_users r ON r.id=l.user_id
            WHERE l.date >= $start AND l.date < $end".($member?" AND l.user_id=$member":"").
            $filter(array('r.username','l.login_ip'))." ORDER BY l.date DESC,l.id DESC LIMIT 2001");
    } elseif($tab==='due') {
        $columns=array('id','username','reseller','date');
        $rows=echo_r_rows($db,"SELECT u.id,u.username,r.username AS reseller,u.exp_date AS date FROM users u
            LEFT JOIN reg_users r ON r.id=u.member_id WHERE u.exp_date >= $now AND u.exp_date < $soon
            AND u.is_trial=0 AND u.enabled=1 AND u.admin_enabled=1".($member?" AND u.member_id=$member":"").
            $filter(array('u.username','r.username'))." ORDER BY u.exp_date,u.id LIMIT 2001");
    } else {
        $columns=array('id','reseller','username','detail','date');
        $cond=$tab==='renewals'?' AND '.echo_r_renew_pred('l.'):($tab==='funds'?" AND l.type LIKE '[<b>UserPanel</b> -> <u>%' AND LOCATE('Credits:',l.type)>0":"");
        $rows=echo_r_rows($db,"SELECT l.id,r.username AS reseller,l.username,l.type AS detail,l.date
            FROM reg_userlog l LEFT JOIN reg_users r ON r.id=l.owner
            WHERE l.date >= $start AND l.date < $end".$cond.($member?" AND l.owner=$member":"").
            $filter(array('r.username','l.username','l.type'))." ORDER BY l.date DESC,l.id DESC LIMIT 2001");
        if($tab==='funds') {
            $limitedBeforeParse=count($rows)>2000;
            $columns=array('id','reseller','username','used','balance','detail','date');
            $rows=array_values(array_filter($rows,function($row){
                // Filter on the exact built-in credit suffix after HTML removal.
                if(!preg_match('/Credits:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*->\s*(-?[0-9]+(?:\.[0-9]+)?)\s*$/D',echo_r_text($row['detail']),$m)) return false;
                return true;
            }));
            foreach($rows as &$row) {
                preg_match('/Credits:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*->\s*(-?[0-9]+(?:\.[0-9]+)?)\s*$/D',echo_r_text($row['detail']),$m);
                $row['used']=number_format((float)$m[1]-(float)$m[2],2,'.','');
                $row['balance']=number_format((float)$m[2],2,'.','');
            } unset($row);
        }
    }
    $limited=isset($limitedBeforeParse)&&$limitedBeforeParse || count($rows)>2000; if($limited) $rows=array_slice($rows,0,2000);
    foreach($rows as &$row) {
        if(isset($row['detail'])) $row['detail']=echo_r_text($row['detail']);
        foreach(array('date','last_login') as $k) if(isset($row[$k])) $row[$k]=echo_r_disp_date($row[$k]);
        if(isset($row['date'])) {
            $day=substr($row['date'],0,10);
            if(!isset($daily[$day])) $daily[$day]=array(0,0);
            if($tab==='credits') { $v=(float)$row['amount']; if($v>=0) $daily[$day][0]+=$v; else $daily[$day][1]-=$v; }
            elseif($tab==='funds') { $v=(float)$row['used']; if($v>=0) $daily[$day][0]+=$v; else $daily[$day][1]-=$v; }
            else $daily[$day][0]++;
        }
    } unset($row);
    if($tab==='renewals' && !$member && $q==='') $summary=echo_r_summary($db,$start,$end);
} catch(Throwable $e) { $error=true; $rows=array(); error_log('ECHO 22F report query failed'); }
if(isset($_GET['csv'])) {
    if($error) { http_response_code(503); exit; }
    header('Content-Type: text/csv; charset=utf-8');
    header('Content-Disposition: attachment; filename="echo-'.$tab.'-'.$month.'.csv"');
    header('Cache-Control: no-store');
    $f=fopen('php://output','w'); fwrite($f,"\xEF\xBB\xBF");
    fputcsv($f,array_map('echo_r_tr',$columns),';');
    foreach($rows as $row) {
        $values=array(); foreach($columns as $col) $values[]=echo_r_csv_value($row[$col] ?? '');
        fputcsv($f,$values,';');
    }
    fclose($f); exit;
}
if($rSettings['sidebar']) include __DIR__.'/header_sidebar.php'; else include __DIR__.'/header.php';
$metrics=array();
if(!$error) {
    $membersShown=array_filter(array_unique(array_column($rows,'reseller')));
    if($tab==='stats') $metrics=array('members'=>count($rows),'total'=>array_sum(array_column($rows,'total')),'active'=>array_sum(array_column($rows,'active')),'amount'=>array_sum(array_column($rows,'amount')));
    elseif($tab==='credits') {
        $added=0;$removed=0;foreach($rows as $item) { $v=(float)$item['amount']; if($v>=0) $added+=$v; else $removed-=$v; }
        $metrics=array('added'=>round($added,2),'removed'=>round($removed,2),'records'=>count($rows),'members'=>count($membersShown));
    } elseif($tab==='funds') $metrics=array('used'=>round(array_sum(array_column($rows,'used')),2),'records'=>count($rows),'members'=>count($membersShown));
    elseif($tab==='logins') $metrics=array('records'=>count($rows),'members'=>count($membersShown),'ips'=>count(array_filter(array_unique(array_column($rows,'IP')))));
    elseif($tab==='activity') $metrics=array('records'=>count($rows),'members'=>count($membersShown));
}
$base=array('tab'=>$tab,'month'=>$month,'member'=>$member,'q'=>$q);
?>
<div class="<?=$rSettings['sidebar']?'content-page':'wrapper'?>"><div class="content"><div class="container-fluid">
<div class="card mt-3"><div class="card-body">
<div class="d-flex flex-wrap justify-content-between align-items-center mb-3">
<h3 class="mb-1"><?=echo_r_h(echo_r_tr('title'))?></h3>
<a class="btn btn-outline-secondary" href="?<?=echo_r_h(http_build_query($base))?>"><?=echo_r_h(echo_r_tr('refresh'))?></a>
</div>
<nav class="d-flex flex-wrap" style="gap:8px">
<?php foreach($tabs as $t) { ?><a class="btn btn-sm <?=$t===$tab?'btn-primary':'btn-outline-secondary'?>" href="?<?=echo_r_h(http_build_query(array_merge($base,array('tab'=>$t,'q'=>''))))?>"><?=echo_r_h(echo_r_tr($t))?></a><?php } ?>
</nav>
</div></div>
<?php if($tab==='stats') { ?><div class="card"><div class="card-body d-flex flex-wrap" style="gap:8px">
<?php foreach(array('add'=>'reg_user.php','manage'=>'reg_users.php','groups'=>'groups.php','packages'=>'packages.php') as $k=>$path) { if(is_file(__DIR__.'/'.$path)) { ?>
<a class="btn btn-sm btn-outline-primary" href="./<?=echo_r_h($path)?>"><?=echo_r_h(echo_r_tr($k))?></a>
<?php }} ?></div></div><?php } ?>
<?php if($error) { ?><div class="alert alert-warning"><?=echo_r_h(echo_r_tr('unavailable'))?></div><?php } else { ?>
<?php if($summary) { ?><div class="row"><?php foreach(array('customers','operations','new_lines','expiring') as $k) { ?>
<div class="col-6 col-lg-3"><div class="card"><div class="card-body"><div class="text-muted"><?=echo_r_h(echo_r_tr($k))?></div><strong class="h2"><?=number_format((int)$summary[$k])?></strong></div></div></div>
<?php } ?></div><p class="text-muted"><?=echo_r_h(echo_r_tr('note'))?></p><?php } ?>
<?php if($metrics) { ?><div class="text-muted mb-2"><?=echo_r_h(echo_r_tr('shown'))?></div><div class="row">
<?php foreach($metrics as $k=>$v) { ?><div class="col-6 col-lg-3"><div class="card"><div class="card-body"><div class="text-muted"><?=echo_r_h(echo_r_tr($k))?></div><strong class="h2"><?=number_format($v,in_array($k,array('amount','used','added','removed'),true)?2:0)?></strong></div></div></div><?php } ?></div><?php } ?>
<?php if($tab==='funds') { ?><p class="text-muted"><?=echo_r_h(echo_r_tr('usage_note'))?></p><?php } ?>
<div class="card"><div class="card-body">
<form method="get" class="form-row align-items-end mb-3">
<input type="hidden" name="tab" value="<?=echo_r_h($tab)?>">
<?php if(!in_array($tab,array('stats','due'),true)) { ?><div class="col-md-3 mb-2"><label><?=echo_r_h(echo_r_tr('month'))?></label>
<input class="form-control" type="month" name="month" value="<?=echo_r_h($month)?>"></div><?php } ?>
<div class="col-md-3 mb-2"><label><?=echo_r_h(echo_r_tr('reseller'))?></label><select class="form-control" name="member"><option value="0"><?=echo_r_h(echo_r_tr('all'))?></option>
<?php foreach($members as $m) { ?><option value="<?=(int)$m['id']?>" <?=((int)$m['id']===$member?'selected':'')?>><?=echo_r_h($m['username'])?></option><?php } ?></select></div>
<div class="col-md-3 mb-2"><label><?=echo_r_h(echo_r_tr('search'))?></label><input class="form-control" type="search" name="q" maxlength="120" value="<?=echo_r_h($q)?>"></div>
<div class="col mb-2"><button type="submit" class="btn btn-primary"><?=echo_r_h(echo_r_tr('filter'))?></button>
<a class="btn btn-outline-primary" href="?<?=echo_r_h(http_build_query(array_merge($base,array('csv'=>1))))?>">CSV</a></div>
</form>
<?php if($limited) { ?><p class="text-warning"><?=echo_r_h(echo_r_tr('limit'))?></p><?php } ?>
<?php if(!in_array($tab,array('due','stats'),true) && $daily) {
  $max=1; foreach($daily as $v) $max=max($max,$v[0],$v[1]);
  $days=array(); $d=new DateTimeImmutable('@'.$start); $d=$d->setTimezone(new DateTimeZone(date_default_timezone_get()));
  while($d->getTimestamp()<$end) { $days[]=$d->format('d.m.Y'); $d=$d->modify('+1 day'); }
?>
<div class="border rounded p-3 mb-3">
<h5><?=echo_r_h(echo_r_tr('chart'))?></h5>
<div class="d-flex justify-content-between align-items-end" style="height:140px;gap:4px">
<?php foreach($days as $day) { $v=$daily[$day]??array(0,0); ?>
<div style="flex:1;min-width:0;text-align:center" title="<?=echo_r_h($day.' | '.$v[0].' / '.$v[1])?>">
<div class="d-flex align-items-end justify-content-center" style="height:112px;gap:2px">
<div class="bg-info" style="width:35%;height:<?=round($v[0]/$max*100,2)?>%"></div>
<?php if(in_array($tab,array('credits','funds'),true)) { ?><div class="bg-warning" style="width:35%;height:<?=round($v[1]/$max*100,2)?>%"></div><?php } ?>
</div><small><?=echo_r_h(substr($day,0,2))?></small>
</div><?php } ?></div>
<?php if($tab==='credits') { ?><small>■ <?=echo_r_h(echo_r_tr('added'))?> &nbsp; <span class="text-warning">■</span> <?=echo_r_h(echo_r_tr('removed'))?></small><?php } ?>
</div><?php } ?>
<div class="table-responsive"><table class="table table-striped table-sm">
<thead><tr><?php foreach($columns as $c) { ?><th><?=echo_r_h(echo_r_tr($c))?></th><?php } ?></tr></thead>
<tbody><?php foreach($rows as $row) { ?><tr><?php foreach($columns as $c) { ?><td><?=echo_r_h($row[$c]??'—')?></td><?php } ?></tr><?php } ?>
<?php if(!$rows) { ?><tr><td colspan="<?=count($columns)?>" class="text-center text-muted"><?=echo_r_h(echo_r_tr('none'))?></td></tr><?php } ?></tbody>
</table></div><small class="text-muted"><?=count($rows)?> <?=echo_r_h(echo_r_tr('total'))?></small>
</div></div>
<?php } ?>
</div></div></div>
<footer class="footer"><div class="container-fluid text-center"><?=getFooter()?></div></footer>
<?php if($rSettings['sidebar']) { echo '</div>'; } ?>
<script src="assets/js/vendor.min.js"></script>
<script src="assets/js/app.min.js"></script>
</body></html>
