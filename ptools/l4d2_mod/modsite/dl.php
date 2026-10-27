<?php
/**
 * 通用 mod 下载器：dl.php?m=<目录名>。
 * files/<m>/ 下除 mod.json 外按文件名排序：单件直接流出，多件按序合流（绕过 10MB 静态限制）。
 */
$m = $_GET['m'] ?? '';
if (!preg_match('/^[A-Za-z0-9_-]+$/', $m)) {
    http_response_code(400);
    exit('bad mod id');
}
$dir = __DIR__ . '/files/' . $m;
if (!is_dir($dir)) {
    http_response_code(404);
    exit('mod not found');
}
$files = [];
$total = 0;
foreach (scandir($dir) as $f) {
    if ($f[0] === '.' || $f === 'mod.json' || !is_file($dir . '/' . $f)) continue;
    $files[] = $f;
    $total += filesize($dir . '/' . $f);
}
if (!$files) {
    http_response_code(404);
    exit('no files');
}
sort($files, SORT_STRING);
$meta = json_decode((string)@file_get_contents($dir . '/mod.json'), true) ?: [];
$outName = count($files) === 1 ? $files[0] : ($meta['filename'] ?? ($m . '.bin'));

header('Content-Type: application/octet-stream');
header('Content-Disposition: attachment; filename="' . rawurlencode($outName) . '"; filename*=UTF-8\'\'' . rawurlencode($outName));
header('Content-Length: ' . $total);
header('X-Content-Type-Options: nosniff');
@set_time_limit(0);
while (ob_get_level() > 0) {
    ob_end_flush();
}
foreach ($files as $f) {
    $fh = fopen($dir . '/' . $f, 'rb');
    if (!$fh) {
        http_response_code(500);
        exit("cannot open: $f");
    }
    while (!feof($fh)) {
        echo fread($fh, 512 * 1024);
        flush();
    }
    fclose($fh);
}
