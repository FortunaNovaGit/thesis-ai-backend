<?php
/**
 * Offline render of the Thesis AI admin dashboard (no WordPress).
 * Usage: php qa/admin_preview.php <plugin-dir> <state: fresh|running|done> > out.html
 * WordPress core admin styles are approximated by a small base stylesheet; this
 * is a layout/UX preview, not a pixel-exact wp-admin screenshot.
 */
declare(strict_types=1);
$plugin = rtrim($argv[1] ?? __DIR__ . '/../plugin/thesis-ai-bridge', '/');
$state = $argv[2] ?? 'done';
define('ABSPATH', '/');
define('THESIS_AI_BRIDGE_VERSION', '0.18.1');
define('THESIS_AI_BRIDGE_URL', '');
class WP_Error { public function __construct(public string $c = '', public string $m = '') {} public function get_error_message(): string { return $this->m; } }
function __($t, $d = null) { return $t; }
function _e($t, $d = null) { echo $t; }
function esc_html($t) { return htmlspecialchars((string)$t, ENT_QUOTES); }
function esc_attr($t) { return htmlspecialchars((string)$t, ENT_QUOTES); }
function esc_html__($t, $d = null) { return esc_html($t); }
function esc_attr__($t, $d = null) { return esc_attr($t); }
function esc_html_e($t, $d = null) { echo esc_html($t); }
function esc_textarea($t) { return esc_html($t); }
function esc_url($u) { return (string)$u; }
function esc_url_raw($u) { return (string)$u; }
function esc_js($t) { return addslashes((string)$t); }
function admin_url($p = '') { return '/wp-admin/' . $p; }
function home_url($p = '') { return 'https://demo.test' . $p; }
function plugins_url($p = '', $f = '') { return '/plugin/' . $p; }
function add_query_arg($a, $u = '') { return $u . '?' . http_build_query((array)$a); }
function wp_nonce_field($a) { echo '<input type="hidden" name="_wpnonce" value="x">'; }
function wp_create_nonce($a) { return 'x'; }
function settings_fields($g) {}
function submit_button($t = 'Save', $c = 'primary', $n = 'submit', $w = true) { echo '<p><button class="button button-' . $c . '">' . esc_html($t) . '</button></p>'; }
function checked($a, $b = true, $e = true) { $r = $a == $b ? ' checked' : ''; if ($e) echo $r; return $r; }
function selected($a, $b = true, $e = true) { $r = $a == $b ? ' selected' : ''; if ($e) echo $r; return $r; }
function disabled($a, $b = true, $e = true) { $r = $a == $b ? ' disabled' : ''; if ($e) echo $r; return $r; }
function current_user_can(...$a) { return true; }
function get_bloginfo($k = '') { return 'Fortuna Nova'; }
function get_current_screen() { return null; }
function get_edit_post_link($id) { return '/wp-admin/post.php?post=' . $id; }
function get_option($k, $d = false) { return $d; }
function update_option($k, $v, $a = null) { return true; }
function is_wp_error($v) { return $v instanceof WP_Error; }
function wp_date($f, $t = null) { return date($f, $t ?? time()); }
function wp_parse_url($u, $c = -1) { return parse_url($u, $c); }
function wp_attachment_is_image($id) { return false; }
function wp_get_attachment_image_url($id, $s = '') { return ''; }
function sanitize_key($v) { return preg_replace('/[^a-z0-9_-]/', '', strtolower((string)$v)); }
function sanitize_text_field($v) { return trim(strip_tags((string)$v)); }
function number_format_i18n($n, $d = 0) { return number_format((float)$n, $d, ',', ' '); }

final class Thesis_AI_Bridge {
    public static function get_settings(): array { return ['plugin_management_enabled' => true, 'site_settings_enabled' => true, 'external_api_enabled' => false]; }
    public static function default_settings(): array { return self::get_settings(); }
    public static function native_abilities_available(): bool { return true; }
    public static function status_payload(): array { return ['bridge_version' => '0.18.1', 'abilities' => 24, 'elementor' => true, 'woocommerce' => true]; }
}
final class Thesis_AI_Site_Chrome { public static function render_admin_card(): void { echo '<section class="tai-card"><div class="tai-card-head"><div><h2>Шапка й підвал</h2><p>(картка шапки)</p></div></div></section>'; } }
final class Thesis_AI_Cloud {
    public static string $state = 'done';
    public static function is_connected(): bool { return self::$state !== 'fresh'; }
    public static function connection(): array { return self::is_connected() ? ['backend_url' => 'https://thesis-ai-backend.onrender.com', 'site_id' => 'site_123456789', 'connected_at' => '2026-12-01T10:00:00Z'] : []; }
    public static function ui_state(): array { return ['prompt' => self::$state === 'fresh' ? '' : 'Створи преміальний магазин шоколадних цукерок Fortuna Nova українською: головна, магазин, контакти.', 'brief' => [], 'renderer' => 'elementor']; }
    public static function brief_media_mode(array $b): string { return 'auto'; }
    public static function last_preflight(): array { return []; }
    public static function active_build(): array {
        return self::$state === 'running' ? ['job_id' => 'job-1', 'status' => 'executing', 'phase' => 'executing', 'stage' => 'local_execution', 'progress' => 54,
            'detail' => 'Build 7/16: elementor-ensure-draft-page', 'prompt' => 'Створи магазин цукерок', 'started_at' => gmdate('c', time() - 140)] : [];
    }
    public static function last_build(): array {
        if (self::$state !== 'done') { return []; }  // 'create' = connected, nothing built yet
        return ['run_id' => 'r1', 'plan_job_id' => 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'status' => 'passed', 'renderer' => 'elementor',
            'quality_summary' => 'Сторінки створено, навігація та SEO на місці.', 'usage' => ['total_tokens' => 27340, 'estimated_cost_usd' => 0.212],
            'pages' => [['id' => 11, 'title' => 'Головна', 'slug' => 'home', 'status' => 'draft', 'url' => 'https://demo.test/'],
                        ['id' => 12, 'title' => 'Про нас', 'slug' => 'about', 'status' => 'draft'], ['id' => 13, 'title' => 'Контакти', 'slug' => 'contact', 'status' => 'draft']],
            'plugins' => [['slug' => 'elementor', 'active' => true], ['slug' => 'woocommerce', 'active' => true]], 'issues' => [], 'failed_actions' => [],
            'visual_review' => ['status' => 'done', 'reviewer' => 'ai', 'score_before' => 6.5, 'score_after' => 8.0, 'rounds' => [['kept' => true, 'applied' => [['op' => 'set_tone', 'section_index' => 2, 'value' => 'soft']]]], 'issues_after' => [], 'art_direction' => ['id' => 'editorial_luxury', 'name' => 'Редакційна розкіш']],
            'prompt' => 'Створи преміальний магазин шоколадних цукерок', 'started_at' => gmdate('c', time() - 600), 'completed_at' => gmdate('c', time() - 300), 'duration_seconds' => 312];
    }
    public static function build_history(): array { return self::$state === 'done' ? [self::last_build()] : []; }
    public static function event_log(): array {
        return self::$state === 'fresh' ? [] : [['type' => 'success', 'message' => 'План готовий. Заплановано 16 контрольованих WordPress-дій.', 'time' => gmdate('c', time() - 200), 'stage' => 'implementation_plan'],
            ['type' => 'info', 'message' => 'Build запущено. Аналізуємо запит і поточний стан сайту.', 'time' => gmdate('c', time() - 260), 'stage' => 'orchestrator']];
    }
    public static function edit_base_job_id(): string { return self::$state === 'done' ? 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa' : ''; }
    public static function last_edit(): array { return []; }
    public static function ensure_worker(): void {}
    public static function nudge_if_stale(int $s = 20): void {}
    public static function dashboard_state(): array { return []; }
}
Thesis_AI_Cloud::$state = $state;
require $plugin . '/includes/class-thesis-ai-bridge-admin.php';
$css = file_get_contents($plugin . '/assets/admin.css');
echo '<!doctype html><html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    . '<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/dashicons/0.9.0/css/dashicons.min.css">'
    . '<style>body{margin:0;background:#f0f0f1;color:#1d2327;font:13px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}'
    . '#adminmenuback{position:fixed;left:0;top:0;bottom:0;width:160px;background:#1d2327}#wpbody{margin-left:160px;padding:10px 20px 40px}'
    . '.button{display:inline-block;border:1px solid #2271b1;color:#2271b1;background:#f6f7f7;border-radius:3px;padding:0 10px;min-height:30px;line-height:2.15;font-size:13px;cursor:pointer;text-decoration:none}'
    . '.button-primary{background:#2271b1;color:#fff}input[type=text],input[type=url],textarea,select{border:1px solid #8c8f94;border-radius:4px;padding:4px 8px;font:inherit}'
    . 'h1{font-size:23px;font-weight:400}h2{font-size:1.3em}@media(max-width:782px){#adminmenuback{display:none}#wpbody{margin-left:0;padding:10px}}'
    . $css . '</style></head><body><div id="adminmenuback"></div><div id="wpbody">';
Thesis_AI_Bridge_Admin::render_page();
echo '</div></body></html>';
