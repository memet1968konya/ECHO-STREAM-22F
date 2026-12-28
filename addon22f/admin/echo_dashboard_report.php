<?php
if (count(get_included_files()) === 1) { http_response_code(403); exit; }
require_once __DIR__.'/echo_report_lib.php';
if (echo_r_allowed()) {
    $echo_r_lang=echo_r_language($rUserInfo,$rAdminSettings);
    list($echoMonth,$echoStart,$echoEnd)=echo_r_month();
    try { $echoSummary=echo_r_summary($db,$echoStart,$echoEnd); }
    catch (Throwable $e) { $echoSummary=null; }
?>
<div class="card mt-2" id="echo-monthly-renewal">
  <div class="card-body">
    <div class="d-flex flex-wrap justify-content-between align-items-center mb-3">
      <h4 class="mb-1"><?=echo_r_h(echo_r_tr('renewals'))?> &middot; <?=echo_r_h($echoMonth)?></h4>
      <a class="btn btn-sm btn-outline-primary" href="./echo_reports.php?tab=renewals"><?=echo_r_h(echo_r_tr('details'))?> &rarr;</a>
    </div>
    <?php if ($echoSummary===null) { ?><div class="text-warning"><?=echo_r_h(echo_r_tr('unavailable'))?></div><?php } else { ?>
    <div class="row">
      <?php foreach (array('customers','operations','new_lines','expiring') as $echoKey) { ?>
      <div class="col-6 col-md-3 mb-2">
        <a class="d-block border rounded p-3 text-reset text-decoration-none" href="./echo_reports.php?tab=<?=$echoKey==='expiring'?'due':'renewals'?>">
        <div class="text-muted"><?=echo_r_h(echo_r_tr($echoKey))?></div>
        <strong class="h3 mb-0"><?=number_format((int)$echoSummary[$echoKey])?></strong></a>
      </div>
      <?php } ?>
    </div>
    <?php } ?>
    <small class="text-muted"><?=echo_r_h(echo_r_tr('note'))?></small>
  </div>
</div>
<?php } ?>
