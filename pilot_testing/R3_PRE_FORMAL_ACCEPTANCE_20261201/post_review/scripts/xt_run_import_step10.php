<?php
// Website half of the Step 10 live-run import (DEVELOPMENT, synthetic case, test database smpf_eval_test only; reset_db
// refuses other names). PREPARED, NOT YET RUN: it runs only after the named G2 review lets a B1 run reach Step 10.
// Input: the engine's Step 10 pending list (X03) of the waiting run and the values the registered generator
// SIMULATED_USER_CONSENSUS wrote for it ({"scores": {"DRxx": {"comprehensibility": n, ...}}} in gen.json).
// Every DR x dimension cell gets exactly the generator's value, unchanged; no neutral confirmation, no skipping.
// Output: the X04 the website exports, for `consensus-import` into the run.
declare(strict_types=1);
require '/var/www/app/src/bootstrap.php';
require APP_ROOT . '/tests/lib.php';

use App\Core\Db;
use App\Domain\Ratings;
use App\Exchange\Exporter;
use App\Exchange\Importer;

$dir = '/tmp/xtrun/';
$x03Name = $argv[1];
$group = $argv[2] ?? 'SIMULATED-SEED5702';
$x03 = (string) file_get_contents($dir . $x03Name);
$gen = json_decode((string) file_get_contents($dir . 'gen10.json'), true);
$out = ['at' => date(DATE_ATOM), 'note' => 'test database smpf_eval_test; synthetic case; values from the registered '
    . 'generator SIMULATED_USER_CONSENSUS, entered unchanged; not anyone\'s rating', 'x03' => $x03Name,
    'x03_sha256' => hash('sha256', $x03), 'generator' => $gen['generator'], 'seed' => $gen['seed']];

reset_db();
$uid = researcher();
$_SESSION = ['uid' => $uid, 'role' => 'researcher'];
$r = Importer::import($x03, $x03Name, $uid);
$out['import'] = ['outcome' => $r['outcome'], 'errors' => $r['errors'] ?? [], 'warnings' => $r['warnings'] ?? []];
if ($r['outcome'] !== 'accepted') {
    echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
    exit(1);
}
$doc = json_decode($x03, true);
[$sid, $warn] = Ratings::createSession($doc['case_id'], 10, $group, $uid);
$out['session'] = ['id' => $sid, 'warnings' => $warn,
    'round_no' => (int) Db::val('SELECT round_no FROM rating_sessions WHERE id = ?', [$sid])];
$items = Db::all('SELECT * FROM rating_items WHERE source_import_id = ? ORDER BY item_id', [$r['import_id']]);
$out['items'] = [];
foreach ($items as $it) {
    $cells = $gen['scores'][$it['item_id']] ?? [];
    $out['items'][$it['item_id']] = ['item_version' => $it['item_version'], 'item_hash' => $it['item_hash'],
        'rating_request' => $it['rating_request'], 'entered' => $cells];
    foreach (Ratings::DIMS as $dim) {
        if (isset($cells[$dim])) {
            Ratings::save((int) $it['id'], $dim, 'confirm', (string) $cells[$dim], $uid);
        }
    }
}
$eid = Exporter::consensus($r['import_id'], $uid);
$x04 = (string) Db::val('SELECT content FROM exports WHERE id = ?', [$eid]);
file_put_contents($dir . 'X04_website.json', $x04);
$out['x04_sha256'] = hash('sha256', $x04);
$out['x04_records'] = count(json_decode($x04, true)['records']);
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
