<?php
/**
 * feudalmodmake.ifree.page — Mod 下载列表页。
 * 扫描 files 下各 mod 目录自动出卡片：mod.json 提供元信息，其余文件视为数据（单件或分卷）。
 */
$base = __DIR__ . '/files';
$mods = [];
if (is_dir($base)) {
    foreach (scandir($base) as $d) {
        if ($d[0] === '.') continue;
        $dir = $base . '/' . $d;
        if (!is_dir($dir)) continue;
        $meta = json_decode((string)@file_get_contents($dir . '/mod.json'), true) ?: [];
        $size = 0;
        $parts = 0;
        foreach (scandir($dir) as $f) {
            if ($f[0] === '.' || $f === 'mod.json' || !is_file($dir . '/' . $f)) continue;
            $size += filesize($dir . '/' . $f);
            $parts++;
        }
        if (!$parts) continue;
        $mods[] = [
            'id' => $d,
            'title' => $meta['title'] ?? $d,
            'desc' => $meta['description'] ?? '',
            'game' => $meta['game'] ?? '',
            'date' => $meta['date'] ?? '',
            'sha256' => $meta['sha256'] ?? '',
            'size' => $size,
            'parts' => $parts,
        ];
    }
}
usort($mods, function ($a, $b) { return strcmp($b['date'], $a['date']); });

function h($s) { return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }
function fmt($b) {
    $u = ['B', 'KB', 'MB', 'GB'];
    $i = 0;
    while ($b >= 1024 && $i < 3) { $b /= 1024; $i++; }
    return sprintf('%.1f %s', $b, $u[$i]);
}
?>
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mod 下载站 · feudalmodmake</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: "Segoe UI", "Microsoft YaHei", system-ui, sans-serif;
    background: #101014; color: #e8e8ec; min-height: 100vh;
    padding: 32px 16px 48px;
  }
  .wrap { max-width: 860px; margin: 0 auto; }
  header { margin-bottom: 28px; }
  h1 { font-size: 26px; letter-spacing: 1px; }
  h1 .accent { color: #f5a623; }
  header p { color: #9a9aa5; margin-top: 6px; font-size: 14px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 16px; }
  .card {
    background: #1a1a21; border: 1px solid #2a2a33; border-radius: 12px;
    padding: 18px 18px 16px; display: flex; flex-direction: column; gap: 10px;
  }
  .card .game {
    align-self: flex-start; font-size: 12px; color: #f5a623;
    border: 1px solid rgba(245,166,35,.45); border-radius: 999px; padding: 2px 10px;
  }
  .card h2 { font-size: 17px; line-height: 1.35; }
  .card .desc { color: #a8a8b3; font-size: 13.5px; line-height: 1.5; flex: 1; word-break: break-word; }
  .meta { color: #7c7c88; font-size: 12.5px; display: flex; flex-wrap: wrap; gap: 6px 14px; }
  .meta code { font-family: Consolas, monospace; font-size: 11px; color: #66666f; word-break: break-all; }
  .dl {
    display: block; text-align: center; text-decoration: none; font-weight: 600;
    background: #f5a623; color: #14140f; border-radius: 9px; padding: 10px 0; font-size: 15px;
  }
  .dl:hover { background: #ffb733; }
  .empty {
    text-align: center; color: #7c7c88; padding: 64px 0; border: 1px dashed #2a2a33; border-radius: 12px;
  }
  footer { margin-top: 36px; color: #66666f; font-size: 12.5px; line-height: 1.8; text-align: center; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Mod <span class="accent">下载站</span></h1>
    <p>游戏 mod 自留地 · 持续更新 · 全部免费</p>
  </header>

  <?php if (!$mods): ?>
    <div class="empty">还没有 mod，先传一个上来吧</div>
  <?php else: ?>
    <div class="grid">
      <?php foreach ($mods as $m): ?>
        <div class="card">
          <?php if ($m['game']): ?><span class="game"><?= h($m['game']) ?></span><?php endif; ?>
          <h2><?= h($m['title']) ?></h2>
          <?php if ($m['desc']): ?><div class="desc"><?= h($m['desc']) ?></div><?php endif; ?>
          <div class="meta">
            <span><?= h(fmt($m['size'])) ?></span>
            <?php if ($m['parts'] > 1): ?><span><?= (int)$m['parts'] ?> 分卷自动合并</span><?php endif; ?>
            <?php if ($m['date']): ?><span><?= h($m['date']) ?></span><?php endif; ?>
            <?php if ($m['sha256']): ?><span><code>SHA256 <?= h(substr($m['sha256'], 0, 16)) ?>…</code></span><?php endif; ?>
          </div>
          <a class="dl" href="dl.php?m=<?= urlencode($m['id']) ?>">下载</a>
        </div>
      <?php endforeach; ?>
    </div>
  <?php endif; ?>

  <footer>
    大文件已自动分卷合并，请用浏览器直接下载（首次打开会先过几秒验证）。<br>
    文件完整性可用页面标注的 SHA-256 校验。
  </footer>
</div>
</body>
</html>
