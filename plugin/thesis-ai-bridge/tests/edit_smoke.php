<?php
/**
 * Offline smoke for v0.16 edits by words: in-place update of an AI page,
 * manual-edit guard, idempotent retry, undo and undo conflict.
 * Uses small in-memory WordPress stubs; real WordPress E2E is separate.
 */
declare(strict_types=1);

namespace {
define('ABSPATH', __DIR__ . '/');
$GLOBALS['meta'] = [];
$GLOBALS['posts'] = [];
$GLOBALS['options'] = [];

class WP_Error {
    public function __construct(private string $code = '', private string $message = '', private mixed $data = null) {}
    public function get_error_code(): string { return $this->code; }
    public function get_error_message(): string { return $this->message; }
}
class WP_Post { public int $ID = 0; public string $post_title = ''; public string $post_type = 'page'; public string $post_status = 'publish'; public int $post_author = 1; public string $post_name = ''; }
class WP_User {}
function __($t, $d = null) { return $t; }
function is_wp_error($v): bool { return $v instanceof WP_Error; }
function sanitize_title($v): string { return strtolower(preg_replace('/[^a-z0-9-]/i', '', (string)$v)); }
function sanitize_text_field($v): string { return trim(strip_tags((string)$v)); }
function sanitize_key($v): string { return preg_replace('/[^a-z0-9_-]/', '', strtolower((string)$v)); }
function sanitize_hex_color($v) { return preg_match('/^#[0-9a-f]{6}$/i', (string)$v) ? $v : null; }
function esc_url_raw($v): string { return (string)$v; }
function wp_kses_post($v): string { return strip_tags((string)$v, '<strong><em><br><a><span>'); }
function absint($v): int { return abs((int)$v); }
function wp_attachment_is_image($id): bool { return false; }
function wp_get_attachment_image_url($id, $s = '') { return false; }
function wp_generate_uuid4(): string { return bin2hex(random_bytes(16)); }
function wp_json_encode($v) { return json_encode($v, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES); }
function wp_slash($v) { return is_string($v) ? addslashes($v) : $v; }
function get_post_meta(int $id, string $k, bool $single = true) { return $GLOBALS['meta'][$id][$k] ?? ''; }
// WordPress unslashes meta values on write.
function update_post_meta(int $id, string $k, $v) { $GLOBALS['meta'][$id][$k] = is_string($v) ? stripslashes($v) : $v; return true; }
function delete_post_meta(int $id, string $k) { unset($GLOBALS['meta'][$id][$k]); return true; }
function get_posts(array $a): array { return array_values(array_filter($GLOBALS['posts'], fn($p) => $p->post_name === $a['name'] && in_array($p->post_status, $a['post_status'], true))); }
function get_post($id) { return $GLOBALS['posts'][$id] ?? null; }
function wp_update_post(array $a, bool $e = false) { $GLOBALS['posts'][$a['ID']]->post_title = $a['post_title'] ?? $GLOBALS['posts'][$a['ID']]->post_title; return $a['ID']; }
function get_post_status($id) { return $GLOBALS['posts'][$id]->post_status; }
function get_permalink($id) { return 'https://demo.test/?p=' . $id; }
function clean_post_cache($id) {}
function is_user_logged_in(): bool { return true; }
function current_user_can(...$a): bool { return true; }
function get_option($k, $d = false) { return $GLOBALS['options'][$k] ?? $d; }
function update_option($k, $v, $a = null) { $GLOBALS['options'][$k] = $v; return true; }
function delete_option($k) { unset($GLOBALS['options'][$k]); return true; }
}

namespace Elementor {
class Doc {
    public function __construct(private int $id) {}
    public function save(array $data): bool { $GLOBALS['meta'][$this->id]['_elementor_data'] = json_encode($data['elements'], JSON_UNESCAPED_UNICODE); return true; }
    public function get_edit_url(): string { return 'edit:' . $this->id; }
}
class Docs { public function get(int $id, bool $c = true) { return new Doc($id); } }
class Files { public int $cleared = 0; public function clear_cache(): void { $this->cleared++; } }
class Plugin { public static $instance; public $documents; public $files_manager; }
Plugin::$instance = new Plugin();
Plugin::$instance->documents = new Docs();
Plugin::$instance->files_manager = new Files();
}

namespace {
class Thesis_AI_Site_Chrome { public const OPTION = 'thesis_ai_bridge_site_chrome'; }
require_once dirname(__DIR__) . '/includes/class-thesis-ai-bridge.php';

function page(int $id, string $slug, bool $ai = true): void {
    $p = new WP_Post(); $p->ID = $id; $p->post_name = $slug; $p->post_title = ucfirst($slug);
    $GLOBALS['posts'][$id] = $p;
    if ($ai) { $GLOBALS['meta'][$id]['_thesis_ai_generated'] = '1'; }
    $GLOBALS['meta'][$id]['_elementor_data'] = '[{"id":"a1","elType":"container","settings":{},"elements":[]}]';
}
function elements(string $title): array {
    return [['id' => 'b1', 'elType' => 'container', 'isInner' => false, 'settings' => [], 'elements' => [
        ['id' => 'b2', 'elType' => 'widget', 'widgetType' => 'heading', 'isInner' => false, 'settings' => ['title' => $title, 'header_size' => 'h1'], 'elements' => []]]]];
}
$apply = new ReflectionMethod('Thesis_AI_Bridge', 'do_elementor_apply_page_edit');
$edit = '12345678-1234-1234-1234-123456789012';
$input = fn(string $slug, string $title, string $id = '12345678-1234-1234-1234-123456789012') =>
    ['title' => 'Home', 'slug' => $slug, 'elements' => elements($title), 'settings' => [], 'edit_id' => $id];

// 1. AI page with a baseline hash: edit applies, keeps status, stores undo + new baseline.
page(10, 'home');
$GLOBALS['meta'][10]['_thesis_ai_elementor_hash'] = Thesis_AI_Bridge::elementor_hash(10);
$original = $GLOBALS['meta'][10]['_elementor_data'];
$r = $apply->invoke(null, $input('home', 'Темніший Hero'));
assert(is_array($r) && $r['status'] === 'publish' && $r['changed'] === true, 'edit applied in place');
assert(str_contains($GLOBALS['meta'][10]['_elementor_data'], 'Темніший Hero'));
$undo = json_decode($GLOBALS['meta'][10]['_thesis_ai_edit_undo'], true);
assert($undo['edit_id'] === $edit && $undo['data'] === $original && !empty($undo['hash_after']), 'undo copy kept');
assert($GLOBALS['meta'][10]['_thesis_ai_elementor_hash'] === Thesis_AI_Bridge::elementor_hash(10), 'baseline updated');

// 2. Retry of the same edit is idempotent: the undo copy still points at the original.
$r = $apply->invoke(null, $input('home', 'Темніший Hero'));
assert(is_array($r));
assert(json_decode($GLOBALS['meta'][10]['_thesis_ai_edit_undo'], true)['data'] === $original, 'retry keeps original undo');

// 3. Owner edits by hand → the next edit is refused, unless explicitly allowed.
$GLOBALS['meta'][10]['_elementor_data'] = '[{"id":"zz","elType":"container","settings":{"hand":"made"},"elements":[]}]';
$second = '22345678-1234-1234-1234-123456789012';
$r = $apply->invoke(null, $input('home', 'Інший заголовок', $second));
assert($r instanceof WP_Error && $r->get_error_code() === 'thesis_ai_owner_edited', 'manual edit protected');
assert(str_contains($GLOBALS['meta'][10]['_elementor_data'], 'hand'), 'manual edit untouched');
Thesis_AI_Bridge::$allow_owner_overwrite = true;
$r = $apply->invoke(null, $input('home', 'Інший заголовок', $second));
Thesis_AI_Bridge::$allow_owner_overwrite = false;
assert(is_array($r) && str_contains(json_decode($GLOBALS['meta'][10]['_thesis_ai_edit_undo'], true)['data'], 'hand'), 'overwrite keeps manual version in undo');

// 4. Undo restores the manual version; a second undo has nothing to restore.
$done = Thesis_AI_Bridge::undo_page_edit(10, $second);
assert($done === true && str_contains($GLOBALS['meta'][10]['_elementor_data'], 'hand'), 'undo restored');
assert(\Elementor\Plugin::$instance->files_manager->cleared === 1, 'elementor css cache cleared');
assert(Thesis_AI_Bridge::undo_page_edit(10, $second) instanceof WP_Error, 'single-level undo');

// 5. Undo refuses when the page changed after the edit.
$third = '32345678-1234-1234-1234-123456789012';
$apply->invoke(null, $input('home', 'Третя правка', $third));
$GLOBALS['meta'][10]['_elementor_data'] = '[{"id":"later","elType":"container","settings":{},"elements":[]}]';
$r = Thesis_AI_Bridge::undo_page_edit(10, $third);
assert($r instanceof WP_Error && $r->get_error_code() === 'thesis_ai_undo_conflict', 'undo conflict detected');

// 6. Foreign pages, unknown slugs and bad edit ids are refused.
page(20, 'about', false);
assert($apply->invoke(null, $input('about', 'X')) instanceof WP_Error, 'foreign page refused');
assert($apply->invoke(null, $input('missing', 'X')) instanceof WP_Error, 'missing page refused');
assert($apply->invoke(null, $input('home', 'X', 'nope')) instanceof WP_Error, 'bad edit id refused');

// 7. Design undo copy round-trips the site design and header/footer options.
update_option('thesis_ai_bridge_site_design', ['primary' => '#111111']);
$state = Thesis_AI_Bridge::design_state();
update_option('thesis_ai_bridge_site_design', ['primary' => '#222222']);
update_option('thesis_ai_bridge_site_chrome', ['header_style' => 'pill']);
Thesis_AI_Bridge::restore_design_state($state);
assert(get_option('thesis_ai_bridge_site_design')['primary'] === '#111111' && get_option('thesis_ai_bridge_site_chrome') === false, 'design restored');

echo "PASS: edit in place, manual-edit guard, idempotent retry, undo, undo conflict, design undo\n";
}
