<?php
/** Offline smoke test for Thesis_AI_Storefront (no WordPress). Run: php tests/storefront_smoke.php */
declare(strict_types=1);
define('ABSPATH', '/');
$GLOBALS['posts'] = [];
$GLOBALS['meta'] = [];
$GLOBALS['options'] = [];
$GLOBALS['actions'] = [];
$GLOBALS['can'] = false;
$GLOBALS['is_shop'] = true;
class WP_Post { public int $ID = 0; public string $post_status = 'draft'; public string $post_type = 'page'; }
class WP_Error {}
function __($t, $d = null) { return $t; }
function esc_html($t) { return htmlspecialchars((string)$t, ENT_QUOTES); }
function esc_html__($t, $d = null) { return esc_html($t); }
function esc_attr($t) { return esc_html($t); }
function esc_url($u) { return (string)$u; }
function add_action(...$a) {}
function add_filter(...$a) {}
function remove_action($hook, $cb) { $GLOBALS['actions'][] = "removed:$hook:$cb"; return true; }
function is_shop() { return $GLOBALS['is_shop']; }
function is_paged() { return false; }
function current_user_can($c) { return $GLOBALS['can']; }
function get_page_by_path($p) { $post = new WP_Post(); $post->ID = 7; $post->post_status = 'publish'; return $post; }
function get_permalink($p) { return 'https://demo.test/contact/'; }
function sanitize_text_field($v) { return trim(strip_tags((string)$v)); }
function sanitize_email($v) { return filter_var((string)$v, FILTER_SANITIZE_EMAIL); }
function sanitize_textarea_field($v) { return trim(strip_tags((string)$v)); }
function wp_date($f) { return '02.12.2026 18:00'; }
function wp_insert_post($a, $e = false) { $GLOBALS['posts'][] = $a; return count($GLOBALS['posts']); }
function is_wp_error($v) { return $v instanceof WP_Error; }
function update_post_meta($id, $k, $v) { $GLOBALS['meta'][$id][$k] = $v; return true; }
function update_option($k, $v, $a = null) { $GLOBALS['options'][$k] = $v; return true; }
function get_option($k, $d = false) { return $GLOBALS['options'][$k] ?? $d; }

require __DIR__ . '/../includes/class-thesis-ai-storefront.php';

function check(bool $ok, string $what): void { if (!$ok) { fwrite(STDERR, "FAIL: $what\n"); exit(1); } echo "ok - $what\n"; }

class FakeForm { public function __construct(private string $t) {} public function title(): string { return $this->t; } }
class FakeSubmission { public function get_posted_data(): array {
    return ['your-name' => 'Олена <b>', 'your-email' => 'olena@example.com', 'your-phone' => '+380', 'your-message' => 'Хочу набір'];
} }

// Foreign forms are ignored entirely.
$abort = false;
Thesis_AI_Storefront::save_lead(new FakeForm('Other form'), $abort, new FakeSubmission());
check(count($GLOBALS['posts']) === 0, 'foreign CF7 form is not captured');
$response = Thesis_AI_Storefront::feedback_response(['status' => 'mail_failed', 'message' => 'err'], []);
check($response['status'] === 'mail_failed', 'no lead saved -> CF7 error is not hidden');

// The AI form: lead saved privately before mail, markup stripped.
Thesis_AI_Storefront::save_lead(new FakeForm('AI Contact'), $abort, new FakeSubmission());
$lead = $GLOBALS['posts'][0] ?? [];
check(($lead['post_type'] ?? '') === 'tai_lead' && ($lead['post_status'] ?? '') === 'private', 'lead stored as private tai_lead');
check(!str_contains((string)$lead['post_title'], '<b>') && str_contains((string)$lead['post_content'], 'Хочу набір'), 'lead content sanitized and kept');
Thesis_AI_Storefront::mark_mail_failed(new FakeForm('AI Contact'));
check(($GLOBALS['meta'][1]['_tai_mail_failed'] ?? '') === '1' && !empty($GLOBALS['options']['thesis_ai_lead_mail_failed']), 'mail failure recorded for the owner');
$response = Thesis_AI_Storefront::feedback_response(['status' => 'mail_failed', 'message' => 'err'], []);
check($response['status'] === 'mail_sent' && str_contains($response['message'], 'Дякуємо'), 'visitor sees success when lead is safe');

// Empty catalogue: visitors get the designed block, editors keep the draft preview.
ob_start(); Thesis_AI_Storefront::render_empty_catalogue(); $html = ob_get_clean();
check(str_contains($html, 'tai-empty-catalogue') && str_contains($html, '/contact/'), 'visitor empty-catalogue block with contact link');
check(in_array('removed:woocommerce_no_products_found:wc_no_products_found', $GLOBALS['actions'], true), 'bare WooCommerce notice replaced');
$GLOBALS['can'] = true;
ob_start(); Thesis_AI_Storefront::render_empty_catalogue(); $html = ob_get_clean();
check($html === '', 'editors are not shown the visitor block');
echo "PASS storefront_smoke\n";
