<?php
/** Offline smoke for the v0.14 header/footer renderer (no WordPress runtime).
 *  `php chrome_smoke.php` runs assertions; `php chrome_smoke.php render cfg.json`
 *  prints {"header":..., "footer":...} for the synthetic preview harness. */
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function sanitize_text_field(string $v): string { return trim(preg_replace('/[\r\n\t ]+/', ' ', strip_tags($v))); }
function esc_html(string $v): string { return htmlspecialchars($v, ENT_QUOTES, 'UTF-8'); }
function esc_attr(string $v): string { return htmlspecialchars($v, ENT_QUOTES, 'UTF-8'); }
function esc_url(string $v): string { return preg_match('~^(https?://|/|#)~', $v) ? htmlspecialchars($v, ENT_QUOTES, 'UTF-8') : ''; }
require_once dirname(__DIR__) . '/includes/class-thesis-ai-site-chrome.php';

if (($argv[1] ?? '') === 'render') {
    $cfg = json_decode((string)file_get_contents($argv[2]), true);
    $c = Thesis_AI_Site_Chrome::sanitize($cfg['chrome']);
    echo json_encode(['header' => Thesis_AI_Site_Chrome::render_header($c, $cfg['nav'], $cfg['home']),
                      'footer' => Thesis_AI_Site_Chrome::render_footer($c, $cfg['nav'], $cfg['home'], 2026)], JSON_UNESCAPED_UNICODE);
    exit;
}

$c = Thesis_AI_Site_Chrome::sanitize(['brand' => 'Fortuna <script>alert(1)</script>Nova', 'tagline' => 'Цукерки ручної роботи',
    'cta_label' => 'Обрати цукерки', 'cta_url' => '/shop/', 'header_style' => 'pill', 'footer_style' => 'dark']);
assert($c['brand'] === 'Fortuna alert(1)Nova' && $c['header_style'] === 'pill' && $c['enabled'] === true);
foreach (['javascript:alert(1)', '//evil.example', 'https://evil.example', '/a b', '/x"onmouseover=1'] as $bad) {
    $x = Thesis_AI_Site_Chrome::sanitize(['brand' => 'B', 'cta_label' => 'Go', 'cta_url' => $bad]);
    assert($x['cta_url'] === '' && $x['cta_label'] === '', 'rejected ' . $bad);
}
$d = Thesis_AI_Site_Chrome::sanitize(['brand' => 'B', 'header_style' => 'evil', 'footer_style' => '<x>']);
assert($d['header_style'] === 'solid' && $d['footer_style'] === 'editorial');
$anchor = Thesis_AI_Site_Chrome::sanitize(['brand' => 'B', 'cta_label' => 'FAQ', 'cta_url' => '#faq']);
assert($anchor['cta_url'] === '#faq');

$nav = [['label' => 'Головна', 'url' => 'https://site.test/', 'current' => true],
        ['label' => 'Магазин <b>', 'url' => 'https://site.test/shop/', 'current' => false]];
$h = Thesis_AI_Site_Chrome::render_header($c, $nav, 'https://site.test/');
assert(str_contains($h, 'class="tai-chrome-header tai-h-pill"'));
assert(str_contains($h, 'aria-current="page"') && substr_count($h, 'aria-current') === 2); // desktop + mobile sheet
assert(str_contains($h, 'href="https://site.test/shop/"') && str_contains($h, 'Магазин &lt;b&gt;'));
assert(!str_contains($h, '<script') && str_contains($h, '<details class="tai-h-mobile">'));
$h2 = Thesis_AI_Site_Chrome::render_header($anchor, [], 'https://site.test/');
assert(str_contains($h2, 'href="https://site.test/#faq"') && !str_contains($h2, 'tai-h-nav'));
$f = Thesis_AI_Site_Chrome::render_footer($c, $nav, 'https://site.test/', 2026);
assert(str_contains($f, 'tai-f-dark') && str_contains($f, '© 2026 Fortuna alert(1)Nova') && str_contains($f, 'tai-f-giant'));
$m = Thesis_AI_Site_Chrome::render_footer(['brand' => 'B', 'footer_style' => 'minimal'], [], 'https://site.test/', 2026);
assert(!str_contains($m, 'tai-f-giant') && !str_contains($m, 'tai-f-cta') && !str_contains($m, 'tai-f-nav'));
echo "PASS: site chrome sanitizer and renderer\n";
