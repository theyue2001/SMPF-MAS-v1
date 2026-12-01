<?php
// Live engine files against the website (test database smpf_eval_test only; reset_db refuses other names).
// XT-07 (build8 revision round), XT-11 / XT-25 (real X05 files). DEVELOPMENT, synthetic case; scores entered here are
// test values, not anyone's rating.
declare(strict_types=1);
require '/var/www/app/src/bootstrap.php';
require APP_ROOT . '/tests/lib.php';

use App\Core\Db;
use App\Domain\Ratings;
use App\Exchange\Exporter;
use App\Exchange\Importer;

$dir = '/tmp/xtlive/';
$out = ['at' => date(DATE_ATOM), 'note' => 'test database smpf_eval_test; synthetic case; scores entered are test values'];
function f(string $n): string { global $dir; return (string) file_get_contents($dir . $n); }

// ---------------- XT-11 / XT-25: real X05 files
reset_db();
$uid = researcher();
$_SESSION = ['uid' => $uid, 'role' => 'researcher'];
$x05 = [];
foreach (['X05-9CBEB82182EF.json' => 'build5 B1 complete (engine 0.23.5)', 'X05-6BE263A1DA8C.json' => 'build0701 A blocked (engine 0.20.0)'] as $file => $label) {
    $bytes = f($file);
    $res = Importer::import($bytes, $file, $uid);
    $row = $res['outcome'] === 'accepted' ? Db::one('SELECT * FROM sealed_results WHERE import_id = ?', [$res['import_id']]) : null;
    $imp = $res['outcome'] === 'accepted' ? Db::one('SELECT warnings FROM exchange_imports WHERE id = ?', [$res['import_id']]) : null;
    $tabs = [];
    if ($row) {
        foreach (['overview', 'evidence', 'needs', 'qfd', 'soc', 'rankings', 'r3', 'dimensions', 'meta'] as $tab) {
            $resp = http('GET', '/results/' . $row['id'], [], ['tab' => $tab]);
            $tabs[$tab] = ['status' => $resp->status, 'bytes' => strlen($resp->body)];
        }
    }
    $doc = json_decode($bytes, true);
    $a = $doc['r3_audit'] ?? [];
    $nine = [
        'UR需求證據追溯' => ['r3_audit.ur_evidence_counts' => $a['ur_evidence_counts'] ?? null, 'r3_audit.evidence_links' => $a['evidence_links'] ?? null],
        '候選UR對照' => ['r3_audit.candidate_ur_mapping' => $a['candidate_ur_mapping'] ?? null],
        '設計假設與規格' => ['r3_audit.design_assumptions' => $a['design_assumptions'] ?? null],
        'UR覆蓋／缺口' => ['r3_audit.coverage' => $a['coverage'] ?? null],
        '關係理由／QFD矩陣' => ['relations' => $doc['relations'] ?? null, 'r3_audit.relation_rationales' => $a['relation_rationales'] ?? null],
        '屋頂／負向影響／相依' => ['roof' => $doc['roof'] ?? null, 'r3_audit.conflicts' => $a['conflicts'] ?? null, 'r3_audit.negative_ur_dr_impacts' => $a['negative_ur_dr_impacts'] ?? null],
        'SOC／評分來源' => ['requirements[].soc_ratings' => array_values(array_filter(array_map(fn ($r) => $r['soc_ratings'] ?? null, $doc['requirements'] ?? []))), 'weights' => $doc['weights'] ?? null, 'r3_audit.rating_records' => $a['rating_records'] ?? null, 'ranking_policy' => $doc['ranking_policy'] ?? null],
        '議題帳／閘門與人工審查' => ['r3_audit.issue_records' => $a['issue_records'] ?? null, 'stage_status' => $doc['stage_status'] ?? null, 'release.mandatory_reviews' => $doc['release']['mandatory_reviews'] ?? null],
        '結果狀態／三種排序／敏感度' => ['release' => $doc['release'] ?? null, 'scores' => $doc['scores'] ?? null],
    ];
    $fields = [];
    foreach ($nine as $cat => $fs) {
        foreach ($fs as $path => $v) {
            $fields[$cat][$path] = $v === null ? 'MISSING' : (is_array($v) ? (count($v) ? 'present:' . count($v) : 'empty（未產生）') : 'present');
        }
    }
    $x05[$file] = ['label' => $label, 'outcome' => $res['outcome'], 'errors' => $res['errors'] ?? [],
        'warnings' => $imp ? json_decode((string) $imp['warnings'], true) : null,
        'stored_sha256' => $row['file_sha256'] ?? null, 'file_sha256' => hash('sha256', $bytes),
        'analysis_status' => $row['analysis_status'] ?? null, 'contains_simulated' => $row['contains_simulated'] ?? null,
        'tabs' => $tabs, 'nine_categories' => $fields];
}
$out['x05'] = $x05;

// ---------------- XT-07: build8 revision round (X01-001, then X01-002 after the upstream change)
reset_db();
$uid = researcher();
$_SESSION = ['uid' => $uid, 'role' => 'researcher'];
$r1 = Importer::import(f('X01-RUN-20261201T005351-75533d-001.json'), 'x01-001.json', $uid);
$x07 = ['x01_001' => $r1['outcome'], 'x01_001_errors' => $r1['errors'] ?? []];
if ($r1['outcome'] === 'accepted') {
    [$sid, $warn] = Ratings::createSession('SYN_R3_LAUNDRY', 5, 'RG-TEST', $uid);
    $v1 = Db::all("SELECT * FROM rating_items WHERE source_import_id = ? ORDER BY item_id", [$r1['import_id']]);
    foreach ($v1 as $i => $it) {
        Ratings::save((int) $it['id'], '', 'confirm', (string) (($i % 5) + 1), $uid);  // test values
    }
    $e1 = Exporter::consensus($r1['import_id'], $uid);
    $x07['round1_items'] = count($v1);
    $x07['round1_x02_records'] = count(json_decode((string) Db::val('SELECT content FROM exports WHERE id = ?', [$e1]), true)['records']);
    $r2 = Importer::import(f('X01-RUN-20261201T005351-75533d-002.json'), 'x01-002.json', $uid);
    $x07['x01_002'] = $r2['outcome'];
    $x07['x01_002_errors'] = $r2['errors'] ?? [];
    $x07['x01_002_warnings'] = $r2['warnings'] ?? [];
    if ($r2['outcome'] === 'accepted') {
        $rows = [];
        foreach (Db::all("SELECT * FROM rating_items WHERE source_import_id = ? ORDER BY item_id", [$r2['import_id']]) as $it) {
            $old = Db::one("SELECT * FROM rating_items WHERE item_id = ? AND item_version = 'v1'", [$it['item_id']]);
            $rat = Ratings::ratingsOf((int) $it['id']);
            $rows[$it['item_id']] = ['v1_superseded' => $old ? $old['superseded_by'] !== null : null,
                'v2_rating' => $rat ? ($rat['']['status'] . ':' . $rat['']['score'] . ($rat['']['rebound_from_item_hash'] ? ' rebound' : '')) : 'unrated',
                'v1_score' => $old ? (Ratings::ratingsOf((int) $old['id'])['']['score'] ?? null) : null];
        }
        $x07['round2'] = $rows;
        [$sid2] = Ratings::createSession('SYN_R3_LAUNDRY', 5, 'RG-TEST', $uid);
        foreach (Db::all("SELECT * FROM rating_items WHERE source_import_id = ? ORDER BY item_id", [$r2['import_id']]) as $i => $it) {
            if (!Ratings::ratingsOf((int) $it['id'])) {
                Ratings::save((int) $it['id'], '', 'confirm', (string) ((($i + 2) % 5) + 1), $uid);  // test values
            }
        }
        $e2 = Exporter::consensus($r2['import_id'], $uid);
        file_put_contents('/tmp/xtlive/X02_round1.json', (string) Db::val('SELECT content FROM exports WHERE id = ?', [$e1]));
        file_put_contents('/tmp/xtlive/X02_round2.json', (string) Db::val('SELECT content FROM exports WHERE id = ?', [$e2]));
        $x07['round2_session_round_no'] = (int) Db::val('SELECT round_no FROM rating_sessions WHERE id = ?', [$sid2]);
        $gone = Db::all("SELECT item_id, superseded_by FROM rating_items WHERE source_import_id = ? AND item_id NOT IN (SELECT item_id FROM rating_items WHERE source_import_id = ?)", [$r1['import_id'], $r2['import_id']]);
        $x07['dropped_from_round2'] = $gone;
        try {
            Db::exec("UPDATE consensus_ratings SET score = 1 WHERE status = 'confirmed' LIMIT 1");
            $x07['old_rating_update'] = 'ALLOWED (unexpected)';
        } catch (Throwable $t) {
            $x07['old_rating_update'] = 'refused: ' . substr($t->getMessage(), 0, 80);
        }
    }
}
$out['xt07'] = $x07;
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
