<?php
// Website half of the live-run import (DEVELOPMENT, synthetic case, test database smpf_eval_test only; reset_db refuses
// other names). Input: the engine's Step 5 pending list (X01) of a waiting B1 run and the values the registered
// generator SIMULATED_USER_CONSENSUS wrote for it (seed in gen.json). Every cell gets exactly the generator's value,
// unchanged; no neutral confirmation. Output: the X02 the website exports, for `consensus-import` into the run.
declare(strict_types=1);
require '/var/www/app/src/bootstrap.php';
require APP_ROOT . '/tests/lib.php';

use App\Core\Db;
use App\Domain\Ratings;
use App\Exchange\Exporter;
use App\Exchange\Importer;

$dir = '/tmp/xtrun/';
$x01Name = $argv[1];
$x01 = (string) file_get_contents($dir . $x01Name);
$gen = json_decode((string) file_get_contents($dir . 'gen.json'), true);
$out = ['at' => date(DATE_ATOM), 'note' => 'test database smpf_eval_test; synthetic case; values from the registered '
    . 'generator SIMULATED_USER_CONSENSUS, entered unchanged; not anyone\'s rating', 'x01' => $x01Name,
    'x01_sha256' => hash('sha256', $x01), 'generator' => $gen['generator'], 'seed' => $gen['seed']];

reset_db();
$uid = researcher();
$_SESSION = ['uid' => $uid, 'role' => 'researcher'];
$r = Importer::import($x01, $x01Name, $uid);
$out['import'] = ['outcome' => $r['outcome'], 'errors' => $r['errors'] ?? [], 'warnings' => $r['warnings'] ?? []];
if ($r['outcome'] !== 'accepted') {
    echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
    exit(1);
}
$doc = json_decode($x01, true);
[$sid, $warn] = Ratings::createSession($doc['case_id'], 5, 'SIMULATED-SEED5701', $uid);
$out['session'] = ['id' => $sid, 'warnings' => $warn,
    'round_no' => (int) Db::val('SELECT round_no FROM rating_sessions WHERE id = ?', [$sid])];
$items = Db::all('SELECT * FROM rating_items WHERE source_import_id = ? ORDER BY item_id', [$r['import_id']]);
$out['items'] = [];
foreach ($items as $it) {
    $score = $gen['scores'][$it['item_id']] ?? null;
    $out['items'][$it['item_id']] = ['item_version' => $it['item_version'], 'item_hash' => $it['item_hash'],
        'rating_request' => $it['rating_request'], 'entered' => $score];
    if ($score !== null) {
        Ratings::save((int) $it['id'], '', 'confirm', (string) $score, $uid);
    }
}
$eid = Exporter::consensus($r['import_id'], $uid);
$x02 = (string) Db::val('SELECT content FROM exports WHERE id = ?', [$eid]);
file_put_contents($dir . 'X02_website.json', $x02);
$out['x02_sha256'] = hash('sha256', $x02);
$out['x02_records'] = count(json_decode($x02, true)['records']);
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
