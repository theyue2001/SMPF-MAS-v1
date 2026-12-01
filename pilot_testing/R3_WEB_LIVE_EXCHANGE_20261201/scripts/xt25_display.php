<?php
declare(strict_types=1);
require '/var/www/app/src/bootstrap.php';
require APP_ROOT . '/tests/lib.php';
use App\Core\Db;
use App\Exchange\Importer;
reset_db();
$uid = researcher();
$_SESSION = ['uid' => $uid, 'role' => 'researcher'];
$bytes = (string) file_get_contents('/tmp/xtlive/X05-9CBEB82182EF.json');
$res = Importer::import($bytes, 'x05.json', $uid);
$id = (int) Db::val('SELECT id FROM sealed_results WHERE import_id = ?', [$res['import_id']]);
$doc = json_decode($bytes, true);
$html = [];
foreach (['overview', 'evidence', 'needs', 'qfd', 'soc', 'rankings', 'r3', 'dimensions', 'meta'] as $t) {
    $html[$t] = http('GET', '/results/' . $id, [], ['tab' => $t])->body;
}
$all = implode("\n", $html);
$want = [
    'evidence ids (evidence tab)' => [array_column($doc['evidence'], 'evidence_id'), $html['evidence']],
    'UR ids (needs tab)' => [array_column($doc['needs'], 'need_id'), $html['needs']],
    'DR ids (qfd tab)' => [array_column($doc['requirements'], 'requirement_id'), $html['qfd']],
    'DR ids (rankings tab)' => [array_column($doc['scores'], 'requirement_id'), $html['rankings']],
    'issue ids (r3 tab)' => [array_column($doc['r3_audit']['issue_records'], 'issue_id'), $html['r3']],
    'candidate mapping ids (r3 tab)' => [array_column($doc['r3_audit']['candidate_ur_mapping'], 'mapping_id'), $html['r3']],
    'conflict ids (r3 tab)' => [array_column($doc['r3_audit']['conflicts'], 'conflict_id'), $html['r3']],
    'design assumption DRs (r3 tab)' => [array_column($doc['r3_audit']['design_assumptions'], 'requirement_id'), $html['r3']],
    'coverage URs (r3 tab)' => [array_column($doc['r3_audit']['coverage'], 'ur_id'), $html['r3']],
    'negative impact URs (r3 tab)' => [array_column($doc['r3_audit']['negative_ur_dr_impacts'], 'need_id'), $html['r3']],
    'evidence link ids (r3 tab)' => [array_column($doc['r3_audit']['evidence_links'], 'evidence_id'), $html['r3']],
    'rating record items (r3 tab)' => [array_column($doc['r3_audit']['rating_records'], 'item_id'), $html['r3']],
    'mandatory review DRs (all tabs)' => [array_merge(...array_column($doc['release']['mandatory_reviews'], 'target_ids')), $all],
    'exchange id (meta tab)' => [[$doc['exchange_id']], $html['meta']],
];
$out = [];
foreach ($want as $label => [$ids, $page]) {
    $ids = array_values(array_unique(array_map('strval', $ids)));
    $missing = array_values(array_filter($ids, fn ($x) => !str_contains($page, htmlspecialchars($x, ENT_QUOTES))));
    $out[$label] = ['expected' => count($ids), 'missing' => $missing];
}
$out['ranks shown for a complete release'] = str_contains($html['rankings'], (string) $doc['scores'][0]['rank_step12_m']);
$out['simulated label shown'] = str_contains($all, 'SIMULATED') || str_contains($all, '模擬');
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
