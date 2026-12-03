<?php
// build13 website half (engine 0.27.0, DEVELOPMENT, synthetic case SYN_R3_LAUNDRY_RCC2; test database smpf_eval_test
// only - reset_db refuses any other name; the website code is not changed). Values come from the registered generator
// SIMULATED_USER_CONSENSUS (the run wrote them; the seed is in the run's log) and are entered unchanged; no neutral
// confirmation; not anyone's rating.
//   php b13_web.php pending <pending X01/X03> <generator file> <rater group> <reset 0|1>
//       imports the engine's pending list, opens the rating session, enters every generator value, exports X02 / X04
//   php b13_web.php sealed <X05>
//       imports a sealed results file and opens the nine result tabs (as XT-25)
declare(strict_types=1);
require '/var/www/app/src/bootstrap.php';
require APP_ROOT . '/tests/lib.php';

use App\Core\Db;
use App\Domain\Ratings;
use App\Exchange\Exporter;
use App\Exchange\Importer;

$dir = '/tmp/b13/';
$mode = $argv[1] ?? '';
$out = ['at' => date(DATE_ATOM), 'mode' => $mode, 'database' => 'smpf_eval_test',
    'note' => 'DEVELOPMENT; synthetic case; generator values entered unchanged; not anyone\'s rating'];

function uid_of(): int
{
    $id = Db::val('SELECT id FROM users WHERE username = ?', ['res1']);
    return $id ? (int) $id : researcher();
}

if ($mode === 'pending') {
    [, , $pf, $gf, $group, $reset] = $argv;
    $bytes = (string) file_get_contents($dir . $pf);
    $gen = json_decode((string) file_get_contents($dir . $gf), true);
    if ($reset === '1') {
        reset_db();
    } else {
        Db::useDatabase('smpf_eval_test');
    }
    $uid = uid_of();
    $_SESSION = ['uid' => $uid, 'role' => 'researcher'];
    $out += ['pending' => $pf, 'pending_sha256' => hash('sha256', $bytes), 'generator_file' => $gf,
        'generator_exchange_id' => $gen['exchange_id'] ?? null, 'reset' => $reset === '1'];
    $r = Importer::import($bytes, $pf, $uid);
    $out['import'] = ['outcome' => $r['outcome'], 'errors' => $r['errors'] ?? [], 'warnings' => $r['warnings'] ?? []];
    if ($r['outcome'] !== 'accepted') {
        echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
        exit(1);
    }
    $doc = json_decode($bytes, true);
    $step = (int) $doc['step'];
    $key = $step === 5 ? 'need_id' : 'requirement_id';
    $scores = [];
    foreach ($gen['records'] as $rec) {
        $scores[$rec[$key] . '|' . ($rec['dimension'] ?? '')] = $rec['consensus_score'];
    }
    [$sid, $warn] = Ratings::createSession($doc['case_id'], $step, $group, $uid);
    $out['session'] = ['id' => $sid, 'warnings' => $warn,
        'round_no' => (int) Db::val('SELECT round_no FROM rating_sessions WHERE id = ?', [$sid])];
    $items = Db::all('SELECT * FROM rating_items WHERE source_import_id = ? ORDER BY item_id', [$r['import_id']]);
    $out['entered'] = [];
    $missing = [];
    foreach ($items as $it) {
        foreach (Ratings::dimsFor($step) as $dim) {
            $k = $it['item_id'] . '|' . $dim;
            if (!array_key_exists($k, $scores)) {
                $missing[] = $k;
                continue;
            }
            Ratings::save((int) $it['id'], $dim, 'confirm', (string) $scores[$k], $uid);
            $out['entered'][$k] = $scores[$k];
        }
    }
    $out['missing'] = $missing;
    $eid = Exporter::consensus($r['import_id'], $uid);
    $content = (string) Db::val('SELECT content FROM exports WHERE id = ?', [$eid]);
    $name = ($step === 5 ? 'X02' : 'X04') . '_website_' . pathinfo($pf, PATHINFO_FILENAME) . '.json';
    file_put_contents($dir . $name, $content);
    $out['export'] = ['file' => $name, 'sha256' => hash('sha256', $content),
        'records' => count(json_decode($content, true)['records'] ?? [])];
} elseif ($mode === 'sealed') {
    $file = $argv[2];
    $bytes = (string) file_get_contents($dir . $file);
    Db::useDatabase('smpf_eval_test');
    $uid = uid_of();
    $_SESSION = ['uid' => $uid, 'role' => 'researcher'];
    $res = Importer::import($bytes, $file, $uid);
    $out['file'] = $file;
    $out['file_sha256'] = hash('sha256', $bytes);
    $out['outcome'] = $res['outcome'];
    $out['errors'] = $res['errors'] ?? [];
    $row = $res['outcome'] === 'accepted' ? Db::one('SELECT * FROM sealed_results WHERE import_id = ?', [$res['import_id']]) : null;
    $imp = $res['outcome'] === 'accepted' ? Db::one('SELECT warnings FROM exchange_imports WHERE id = ?', [$res['import_id']]) : null;
    $out['warnings'] = $imp ? json_decode((string) $imp['warnings'], true) : ($res['warnings'] ?? []);
    $out['stored_sha256'] = $row['file_sha256'] ?? null;
    $out['analysis_status'] = $row['analysis_status'] ?? null;
    $out['contains_simulated'] = $row['contains_simulated'] ?? null;
    $out['tabs'] = [];
    if ($row) {
        foreach (['overview', 'evidence', 'needs', 'qfd', 'soc', 'rankings', 'r3', 'dimensions', 'meta'] as $tab) {
            $resp = http('GET', '/results/' . $row['id'], [], ['tab' => $tab]);
            $out['tabs'][$tab] = ['status' => $resp->status, 'bytes' => strlen($resp->body)];
        }
    }
    $doc = json_decode($bytes, true);
    $a = $doc['r3_audit'] ?? [];
    $out['records'] = ['design_assumptions' => count($a['design_assumptions'] ?? []),
        'issue_records' => count($a['issue_records'] ?? []), 'evidence_links' => count($a['evidence_links'] ?? []),
        'coverage' => count($a['coverage'] ?? []), 'rating_records' => count($a['rating_records'] ?? []),
        'requirements' => count($doc['requirements'] ?? []), 'needs' => count($doc['needs'] ?? [])];
} else {
    fwrite(STDERR, "mode: pending | sealed\n");
    exit(2);
}
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
