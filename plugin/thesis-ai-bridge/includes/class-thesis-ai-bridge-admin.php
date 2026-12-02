<?php

declare(strict_types=1);

if (!defined('ABSPATH')) {
    exit;
}

final class Thesis_AI_Bridge_Admin {
    private const OPTION_SETTINGS = 'thesis_ai_bridge_settings';
    private const OPTION_BACKEND_URL = 'thesis_ai_bridge_backend_url';

    public static function init(): void {
        add_action('admin_menu', [self::class, 'admin_menu']);
        add_action('admin_init', [self::class, 'register_settings']);
        add_action('admin_enqueue_scripts', [self::class, 'enqueue_assets']);
        add_action('admin_post_thesis_ai_connect', [self::class, 'connect']);
        add_action('admin_post_thesis_ai_disconnect', [self::class, 'disconnect']);
        add_action('admin_post_thesis_ai_check', [self::class, 'check']);
        add_action('admin_post_thesis_ai_build', [self::class, 'build']);
        add_action('admin_post_thesis_ai_demo_build', [self::class, 'demo_build']);
        add_action('admin_post_thesis_ai_publish_build', [self::class, 'publish_build']);
        add_action('admin_post_thesis_ai_edit', [self::class, 'edit']);
        add_action('admin_post_thesis_ai_undo_edit', [self::class, 'undo_edit']);
        add_action('wp_ajax_thesis_ai_build_status', [self::class, 'build_status']);
        add_action('wp_ajax_thesis_ai_save_ui_state', [self::class, 'save_ui_state']);
        add_action('wp_ajax_thesis_ai_preflight', [self::class, 'preflight']);
        add_action('admin_notices', [self::class, 'abilities_notice']);
    }

    public static function admin_menu(): void {
        add_menu_page(
            __('AI Website Builder', 'thesis-ai-bridge'),
            __('AI Website Builder', 'thesis-ai-bridge'),
            'manage_options',
            'thesis-ai-builder',
            [self::class, 'render_page'],
            'dashicons-superhero-alt',
            58
        );
    }

    public static function enqueue_assets(string $hook): void {
        if ($hook !== 'toplevel_page_thesis-ai-builder') {
            return;
        }
        wp_enqueue_style(
            'thesis-ai-admin',
            plugins_url('assets/admin.css', THESIS_AI_BRIDGE_FILE),
            [],
            THESIS_AI_BRIDGE_VERSION
        );
        wp_enqueue_media(); // First-party WordPress image picker; optional and admin-only.
        wp_enqueue_script(
            'thesis-ai-admin',
            plugins_url('assets/admin.js', THESIS_AI_BRIDGE_FILE),
            [],
            THESIS_AI_BRIDGE_VERSION,
            true
        );
        wp_localize_script('thesis-ai-admin', 'ThesisAIAdmin', [
            'ajaxUrl' => admin_url('admin-ajax.php'),
            'statusNonce' => wp_create_nonce('thesis_ai_build_status'),
            'uiNonce' => wp_create_nonce('thesis_ai_save_ui_state'),
            'preflightNonce' => wp_create_nonce('thesis_ai_preflight'),
            'pollMs' => 1400,
            'hasActiveBuild' => !empty(Thesis_AI_Cloud::active_build()['job_id']),
            'labels' => [
                'ready' => __('Готово до запуску', 'thesis-ai-bridge'),
                'pollError' => __('Не вдалося оновити статус. Повторюємо автоматично…', 'thesis-ai-bridge'),
                'preflightRunning' => __('Перевіряємо WordPress…', 'thesis-ai-bridge'),
                'preflightDone' => __('Preflight завершено', 'thesis-ai-bridge'),
            ],
        ]);
    }

    public static function register_settings(): void {
        register_setting(
            'thesis_ai_bridge_settings_group',
            self::OPTION_SETTINGS,
            [
                'type' => 'array',
                'sanitize_callback' => ['Thesis_AI_Bridge', 'sanitize_settings'],
                'default' => Thesis_AI_Bridge::default_settings(),
            ]
        );
        register_setting(
            'thesis_ai_backend_group',
            self::OPTION_BACKEND_URL,
            [
                'type' => 'string',
                'sanitize_callback' => 'esc_url_raw',
                'default' => defined('THESIS_AI_CLOUD_URL') ? (string)THESIS_AI_CLOUD_URL : '',
            ]
        );
    }

    public static function abilities_notice(): void {
        if (!current_user_can('manage_options') || Thesis_AI_Bridge::native_abilities_available()) {
            return;
        }
        $screen = get_current_screen();
        if ($screen && $screen->id === 'toplevel_page_thesis-ai-builder') {
            return; // Diagnostics are shown inside the dashboard instead of a noisy global notice.
        }
        echo '<div class="notice notice-info"><p>';
        echo esc_html__('AI Website Builder: WordPress Abilities API is unavailable, so the secure fallback bridge is active.', 'thesis-ai-bridge');
        echo '</p></div>';
    }

    public static function connect(): void {
        self::require_admin('thesis_ai_connect');
        $backend = isset($_POST['backend_url']) ? esc_url_raw(wp_unslash((string)$_POST['backend_url'])) : '';
        update_option(self::OPTION_BACKEND_URL, $backend, false);
        $result = Thesis_AI_Cloud::connect($backend);
        self::redirect_with_result('connect', $result);
    }

    public static function disconnect(): void {
        self::require_admin('thesis_ai_disconnect');
        $result = Thesis_AI_Cloud::disconnect();
        self::redirect_with_result('disconnect', $result);
    }

    public static function check(): void {
        self::require_admin('thesis_ai_check');
        $result = Thesis_AI_Cloud::check_connection();
        self::redirect_with_result('check', $result);
    }

    /** Optional facts complement a free prompt; they never authorize invented claims. */
    private static function collect_optional_brief(array $input): array {
        $fields = [
            'brand' => 100, 'site_type' => 100, 'audience' => 160,
            'pages' => 220, 'style' => 160, 'facts' => 480,
        ];
        $brief = [];
        foreach ($fields as $key => $limit) {
            $raw = isset($input['brief_' . $key]) && is_scalar($input['brief_' . $key])
                ? (string)wp_unslash((string)$input['brief_' . $key]) : '';
            $value = sanitize_text_field($raw);
            $brief[$key] = function_exists('mb_substr') ? mb_substr($value, 0, $limit) : substr($value, 0, $limit);
        }
        // Explicit product names are separate from future catalogue size.
        // Keep a small, sanitized owner-confirmed list, not inferred items.
        $selected_hero = isset($input['brief_hero_image_id']) ? absint(wp_unslash((string)$input['brief_hero_image_id'])) : 0;
        $brief['hero_image_id'] = $selected_hero > 0 && wp_attachment_is_image($selected_hero) ? (string)$selected_hero : '';
        $second_hero = isset($input['brief_hero_secondary_image_id']) ? absint(wp_unslash((string)$input['brief_hero_secondary_image_id'])) : 0;
        $brief['hero_secondary_image_id'] = $second_hero > 0 && $second_hero !== $selected_hero && wp_attachment_is_image($second_hero) ? (string)$second_hero : '';
        $raw_products = isset($input['brief_products']) && is_scalar($input['brief_products'])
            ? (string)wp_unslash((string)$input['brief_products']) : '';
        $names = [];
        foreach (preg_split('/[\r\n;]+/u', $raw_products) ?: [] as $raw_name) {
            $name = trim(sanitize_text_field((string)$raw_name), " \t\n\r\0\x0B«»\"");
            if ($name === '' || !preg_match('/[[:alpha:]]/u', $name)) { continue; }
            $name = function_exists('mb_substr') ? mb_substr($name, 0, 90) : substr($name, 0, 90);
            if (!in_array($name, $names, true)) { $names[] = $name; }
            if (count($names) >= 4) { break; }
        }
        $brief['products'] = implode("\n", $names);
        $raw_count = isset($input['brief_product_count']) && is_scalar($input['brief_product_count'])
            ? trim((string)wp_unslash((string)$input['brief_product_count'])) : '';
        $brief['product_count'] = $raw_count !== '' && preg_match('/^\d{1,4}$/', $raw_count)
            ? (string)min(1000, (int)$raw_count) : '';
        $raw_colors = isset($input['brief_colors']) && is_scalar($input['brief_colors'])
            ? (string)wp_unslash((string)$input['brief_colors']) : '';
        $brief['colors'] = preg_match('/^#[A-Fa-f0-9]{6}(\s*,\s*#[A-Fa-f0-9]{6}){0,3}$/', trim($raw_colors))
            ? trim($raw_colors) : '';
        $assets = isset($input['brief_assets']) && is_scalar($input['brief_assets'])
            ? sanitize_key(wp_unslash((string)$input['brief_assets'])) : '';
        $brief['assets'] = in_array($assets, ['existing', 'none', 'unsure'], true) ? $assets : 'unsure';
        // v0.13: AI images are the default. The owner opts OUT explicitly with
        // "reuse_only"; any other/legacy value means automatic imagery. The
        // operator still has to enable generation on Render (cost guard).
        $mode = isset($input['brief_media_mode']) ? sanitize_key(wp_unslash((string)$input['brief_media_mode'])) : '';
        $brief['media_mode'] = $mode === 'reuse_only' ? 'reuse_only' : 'auto';
        $brief['media_mode_v'] = '13';
        return $brief;
    }

    private static function enrich_prompt(string $prompt, array $brief): string {
        $labels = [
            'brand' => 'Назва бренду', 'site_type' => 'Тип сайту',
            'audience' => 'Цільова аудиторія', 'pages' => 'Бажані сторінки',
            'product_count' => 'Очікувана кількість товарів у каталозі',
            'style' => 'Дизайн-побажання (AI сам проєктує структуру)',
            'colors' => 'Брендові кольори HEX',
            'facts' => 'ПІДТВЕРДЖЕНІ факти для відвідувачів',
        ];
        $lines = [];
        foreach ($labels as $key => $label) {
            if (!empty($brief[$key])) { $lines[] = $label . ': ' . $brief[$key]; }
        }
        if (!empty($brief['products'])) {
            $names = array_filter(array_map('trim', explode("\n", (string)$brief['products'])));
            $quoted = array_map(static fn($name) => '«' . $name . '»', array_slice($names, 0, 4));
            $lines[] = 'ПІДТВЕРДЖЕНІ назви демотоварів (тільки WooCommerce Draft): ' . implode('; ', $quoted);
        }
        if (($brief['assets'] ?? 'unsure') === 'none') {
            $lines[] = 'Власних фотографій немає. Не видавай абстрактну графіку за фото реального товару.';
        } elseif (($brief['assets'] ?? 'unsure') === 'existing') {
            $lines[] = 'Є власні медіа у бібліотеці WordPress: використовуй тільки придатні зображення.';
        }
        if (!$lines) { return $prompt; }
        $lines[] = 'Кількість товарів — планована місткість каталогу, не дозвіл вигадати товари, склад, ціни, залишки чи фото.';
        return trim($prompt) . "\n\n[Уточнені параметри від власника сайту]\n" . implode("\n", $lines);
    }

    public static function build(): void {
        self::require_admin('thesis_ai_build');
        $prompt = isset($_POST['website_prompt']) ? sanitize_textarea_field(wp_unslash((string)$_POST['website_prompt'])) : '';
        $renderer = isset($_POST['renderer']) ? sanitize_key(wp_unslash((string)$_POST['renderer'])) : 'elementor';
        $renderer = in_array($renderer, ['elementor', 'gutenberg', 'auto'], true) ? $renderer : 'elementor';
        $brief = self::collect_optional_brief($_POST);
        $full_prompt = self::enrich_prompt($prompt, $brief);
        if ((function_exists('mb_strlen') ? mb_strlen($full_prompt) : strlen($full_prompt)) > 6000) {
            self::redirect_with_result('build', new WP_Error('thesis_ai_brief_long', __('Опис і додаткові параметри перевищують 6000 символів. Скоротіть текст перед запуском.', 'thesis-ai-bridge')));
            return;
        }
        $allow_plugins = !empty($_POST['allow_approved_plugins']);
        $allow_setup = !empty($_POST['allow_site_setup']);

        $settings = Thesis_AI_Bridge::get_settings();
        $settings['plugin_management_enabled'] = $allow_plugins;
        $settings['site_settings_enabled'] = $allow_setup;
        update_option(self::OPTION_SETTINGS, Thesis_AI_Bridge::sanitize_settings($settings), false);
        Thesis_AI_Cloud::save_ui_state([
            'prompt' => $prompt,
            'brief' => $brief,
            'renderer' => $renderer,
            'allow_approved_plugins' => $allow_plugins,
            'allow_site_setup' => $allow_setup,
        ]);
        $result = Thesis_AI_Cloud::start_build($full_prompt, $renderer);
        self::redirect_with_result('build', $result);
    }

    public static function build_status(): void {
        if (!current_user_can('manage_options')) {
            wp_send_json_error(['message' => __('Insufficient permissions.', 'thesis-ai-bridge')], 403);
        }
        check_ajax_referer('thesis_ai_build_status', 'nonce');
        // v0.7.2: the browser is an observer, not the execution engine. A
        // WordPress background worker advances planning/actions/verification, so
        // leaving or refreshing this page no longer pauses the build.
        Thesis_AI_Cloud::ensure_worker();
        Thesis_AI_Cloud::nudge_if_stale(20);
        $result = Thesis_AI_Cloud::active_build();
        if (!$result) {
            wp_send_json_success([
                'build' => ['status' => 'completed', 'stage' => 'completed', 'progress' => 100, 'reload' => true],
                'events' => Thesis_AI_Cloud::event_log(),
            ]);
        }
        wp_send_json_success([
            'build' => $result,
            'events' => Thesis_AI_Cloud::event_log(),
        ]);
    }

    public static function save_ui_state(): void {
        if (!current_user_can('manage_options')) {
            wp_send_json_error(['message' => __('Insufficient permissions.', 'thesis-ai-bridge')], 403);
        }
        check_ajax_referer('thesis_ai_save_ui_state', 'nonce');
        $state = Thesis_AI_Cloud::save_ui_state([
            'prompt' => isset($_POST['prompt']) ? wp_unslash((string)$_POST['prompt']) : '',
            'brief' => self::collect_optional_brief($_POST),
            'renderer' => isset($_POST['renderer']) ? sanitize_key(wp_unslash((string)$_POST['renderer'])) : 'elementor',
            'allow_approved_plugins' => !empty($_POST['allow_approved_plugins']),
            'allow_site_setup' => !empty($_POST['allow_site_setup']),
        ]);
        wp_send_json_success(['state' => $state]);
    }

    public static function preflight(): void {
        if (!current_user_can('manage_options')) {
            wp_send_json_error(['message' => __('Insufficient permissions.', 'thesis-ai-bridge')], 403);
        }
        check_ajax_referer('thesis_ai_preflight', 'nonce');
        $result = Thesis_AI_Cloud::run_preflight();
        if (is_wp_error($result)) {
            wp_send_json_error(['message' => $result->get_error_message()], 200);
        }
        unset($result['snapshot']);
        wp_send_json_success($result);
    }

    public static function demo_build(): void {
        self::require_admin('thesis_ai_demo_build');
        $prompt = isset($_POST['website_prompt']) ? sanitize_textarea_field(wp_unslash((string)$_POST['website_prompt'])) : '';
        $result = Thesis_AI_Cloud::demo_build($prompt);
        self::redirect_with_result('demo', $result);
    }

    public static function edit(): void {
        self::require_admin('thesis_ai_edit');
        $instruction = isset($_POST['edit_instruction']) ? sanitize_textarea_field(wp_unslash((string)$_POST['edit_instruction'])) : '';
        $result = Thesis_AI_Cloud::start_edit($instruction, !empty($_POST['allow_overwrite']));
        self::redirect_with_result('edit', $result);
    }

    public static function undo_edit(): void {
        self::require_admin('thesis_ai_undo_edit');
        $result = Thesis_AI_Cloud::undo_last_edit();
        self::redirect_with_result('undo_edit', $result);
    }

    /** v0.16 "Правки словами" card. */
    private static function render_edit_card(bool $connected, array $active): void {
        $base = Thesis_AI_Cloud::edit_base_job_id();
        $busy = !empty($active['job_id']);
        $edit = Thesis_AI_Cloud::last_edit();
        echo '<section class="tai-card tai-edit-card" id="thesis-ai-edits"><div class="tai-card-head"><div><h2><span class="dashicons dashicons-edit-large"></span>'
            . esc_html__('Правки словами', 'thesis-ai-bridge') . '</h2><p>'
            . esc_html__('Напишіть, що змінити на готовому сайті. AI змінить лише це, перевірить результат і збереже копію для скасування.', 'thesis-ai-bridge')
            . '</p></div></div>';
        if (!$connected || $base === '') {
            echo '<div class="tai-empty">' . esc_html($connected
                ? __('Доступно після першої збірки сайту на Elementor у версії 0.16+.', 'thesis-ai-bridge')
                : __('Спочатку підключіть AI Builder.', 'thesis-ai-bridge')) . '</div></section>';
            return;
        }
        $examples = ['Зроби Hero темнішим', 'FAQ по центру і компактніше', 'Прибери секцію з командою',
            'Акцентний колір зелений', 'Темний підвал і прозора шапка', 'Заголовок Hero «Цукерки ручної роботи»'];
        echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '" class="tai-edit-form">';
        wp_nonce_field('thesis_ai_edit');
        echo '<input type="hidden" name="action" value="thesis_ai_edit">';
        echo '<textarea name="edit_instruction" rows="3" maxlength="600" required placeholder="' . esc_attr__('Наприклад: зроби перший екран темнішим, а заголовок більшим', 'thesis-ai-bridge') . '"' . ($busy ? ' disabled' : '') . '></textarea>';
        echo '<div class="tai-edit-examples">';
        foreach ($examples as $example) {
            echo '<button type="button" class="tai-chip" data-edit-example="' . esc_attr($example) . '">' . esc_html($example) . '</button>';
        }
        echo '</div>';
        echo '<label class="tai-edit-overwrite"><input type="checkbox" name="allow_overwrite" value="1"> '
            . esc_html__('Дозволити перезаписати сторінки, які я змінював вручну в Elementor (копія для скасування збережеться)', 'thesis-ai-bridge') . '</label>';
        echo '<p class="tai-edit-actions"><button class="button button-primary tai-primary"' . ($busy ? ' disabled' : '') . '>' . esc_html__('Застосувати правку', 'thesis-ai-bridge') . '</button>';
        echo '<small>' . esc_html__('Опубліковані сторінки залишаться опублікованими. Текст AI може лише використовувати факти, що вже є на сторінці або написані вами.', 'thesis-ai-bridge') . '</small></p>';
        echo '</form>';
        if ($edit) {
            self::render_edit_report($edit, $busy);
        }
        echo '</section>';
    }

    private static function render_edit_report(array $edit, bool $busy): void {
        $report = (array)($edit['report'] ?? []);
        $status = (string)($edit['status'] ?? '');
        $labels = ['applied' => __('Застосовано', 'thesis-ai-bridge'), 'no_change' => __('Без змін', 'thesis-ai-bridge'),
            'failed' => __('Не застосовано', 'thesis-ai-bridge'), 'undone' => __('Скасовано', 'thesis-ai-bridge')];
        echo '<div class="tai-edit-report is-' . esc_attr($status) . '">';
        echo '<div class="tai-edit-report-head"><span class="tai-status-pill">' . esc_html($labels[$status] ?? $status) . '</span><strong>«'
            . esc_html(self::truncate((string)($edit['instruction'] ?? ''), 140)) . '»</strong><small>' . esc_html(self::format_datetime((string)($edit['at'] ?? ''))) . '</small></div>';
        echo '<p>' . esc_html((string)($edit['message'] ?? '')) . '</p>';
        if (!empty($report['summary'])) {
            echo '<p class="tai-edit-summary">' . esc_html((string)$report['summary']) . '</p>';
        }
        $applied = (array)($report['applied'] ?? []);
        if ($applied && $status !== 'no_change') {
            echo '<ul class="tai-edit-list ok">';
            foreach (array_slice($applied, 0, 12) as $item) {
                echo '<li>✓ ' . esc_html((string)($item['label'] ?? $item['op'] ?? '')) . '</li>';
            }
            echo '</ul>';
        }
        $rejected = (array)($report['rejected'] ?? []);
        if ($rejected) {
            echo '<ul class="tai-edit-list no">';
            foreach (array_slice($rejected, 0, 12) as $item) {
                echo '<li>✕ ' . esc_html((string)($item['label'] ?? '')) . ' — ' . esc_html((string)($item['reason'] ?? '')) . '</li>';
            }
            echo '</ul>';
        }
        foreach (array_merge((array)($report['unsupported'] ?? []), (array)($edit['failed'] ?? []), (array)($edit['undo_skipped'] ?? [])) as $note) {
            echo '<p class="tai-edit-note">' . esc_html((string)$note) . '</p>';
        }
        $visual = (array)($report['visual_check'] ?? []);
        if (($visual['status'] ?? '') === 'done') {
            $warn = (array)($visual['new_warnings'] ?? []);
            echo '<p class="tai-edit-check">' . esc_html($warn
                ? sprintf(__('Перевірка рендеру: верстка ціла, але є зауваження (%s) — перегляньте сторінку.', 'thesis-ai-bridge'), implode(', ', $warn))
                : __('Перевірка рендеру: нових дефектів верстки не знайдено.', 'thesis-ai-bridge')) . '</p>';
        } elseif (($visual['status'] ?? '') === 'unavailable') {
            echo '<p class="tai-edit-check">' . esc_html__('Перевірку рендеру не виконано (Chromium недоступний на backend). Перегляньте сторінку самі.', 'thesis-ai-bridge') . '</p>';
        }
        if ($status === 'applied' && !empty($edit['undo_available'])) {
            echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '" class="tai-edit-undo">';
            wp_nonce_field('thesis_ai_undo_edit');
            echo '<input type="hidden" name="action" value="thesis_ai_undo_edit"><button class="button"' . ($busy ? ' disabled' : '') . '>'
                . esc_html__('↶ Скасувати цю правку', 'thesis-ai-bridge') . '</button></form>';
        }
        echo '</div>';
    }

    public static function publish_build(): void {
        self::require_admin('thesis_ai_publish_build');
        $result = Thesis_AI_Cloud::publish_last_build();
        self::redirect_with_result('publish', $result);
    }

    public static function render_page(): void {
        if (!current_user_can('manage_options')) {
            return;
        }
        $connected = Thesis_AI_Cloud::is_connected();
        $connection = Thesis_AI_Cloud::connection();
        $last_build = Thesis_AI_Cloud::last_build();
        $active_build = Thesis_AI_Cloud::active_build();
        $history = Thesis_AI_Cloud::build_history();
        if (!$history && $last_build) {
            $history = [$last_build];
        }
        $events = Thesis_AI_Cloud::event_log();
        $ui_state = Thesis_AI_Cloud::ui_state();
        $preflight = Thesis_AI_Cloud::last_preflight();
        $settings = Thesis_AI_Bridge::get_settings();
        $status = Thesis_AI_Bridge::status_payload();
        $backend_url = (string)get_option(self::OPTION_BACKEND_URL, defined('THESIS_AI_CLOUD_URL') ? (string)THESIS_AI_CLOUD_URL : '');
        $message = isset($_GET['thesis_ai_message']) ? sanitize_text_field(wp_unslash((string)$_GET['thesis_ai_message'])) : '';
        $error = isset($_GET['thesis_ai_error']) ? sanitize_text_field(wp_unslash((string)$_GET['thesis_ai_error'])) : '';
        // Keep the free-form text separate from appended structured constraints.
        $prompt = (string)($ui_state['prompt'] ?? ($active_build['prompt'] ?? ''));
        $brief = (array)($ui_state['brief'] ?? []);
        $renderer = (string)($active_build['renderer'] ?? ($ui_state['renderer'] ?? 'elementor'));
        $allow_plugins = array_key_exists('allow_approved_plugins', $ui_state) ? !empty($ui_state['allow_approved_plugins']) : !empty($settings['plugin_management_enabled']);
        $allow_setup = array_key_exists('allow_site_setup', $ui_state) ? !empty($ui_state['allow_site_setup']) : !empty($settings['site_settings_enabled']);
        $progress = max(0, min(100, (int)($active_build['progress'] ?? (($last_build['status'] ?? '') === 'passed' ? 100 : 0))));
        $stage = (string)($active_build['stage'] ?? (($last_build['status'] ?? '') === 'passed' ? 'completed' : 'idle'));
        $detail = (string)($active_build['detail'] ?? (($last_build['quality_summary'] ?? '') ?: __('Опишіть сайт і запустіть створення.', 'thesis-ai-bridge')));
        $planned_pages = self::planned_pages($active_build, $last_build);
        $agent_mode = (string)($connection['agent_mode'] ?? ($last_build['agent_mode'] ?? ''));
        $model = (string)($connection['model'] ?? ($last_build['model'] ?? ''));
        $model_router = (array)($connection['model_router'] ?? ($last_build['model_router'] ?? []));
        ?>
        <?php
        $running = !empty($active_build['job_id']);
        $has_site = !$running && $connected && !empty($last_build['pages']);
        $mode = !$connected ? 'onboard' : ($running ? 'running' : ($has_site ? 'ready' : 'create'));
        ?>
        <div class="wrap thesis-ai-app tai-v17" id="thesis-ai-app" data-stage="<?php echo esc_attr($stage); ?>" data-mode="<?php echo esc_attr($mode); ?>">
            <?php if ($message) : ?><div class="notice notice-success is-dismissible"><p><?php echo esc_html($message); ?></p></div><?php endif; ?>
            <?php if ($error) : ?><div class="notice notice-error is-dismissible"><p><?php echo esc_html($error); ?></p></div><?php endif; ?>

            <section class="tai-header">
                <div class="tai-brand">
                    <span class="tai-brand-mark"><span class="dashicons dashicons-superhero-alt"></span></span>
                    <div>
                        <h1>Thesis AI <span>Конструктор сайтів</span></h1>
                        <p><?php echo esc_html__('Опишіть бізнес — AI спланує сторінки, напише тексти, створить дизайн і збере сайт в Elementor.', 'thesis-ai-bridge'); ?></p>
                    </div>
                </div>
                <div class="tai-site-pill">
                    <span class="dashicons dashicons-admin-site-alt3"></span>
                    <div><strong><?php echo esc_html(get_bloginfo('name') ?: __('Поточний сайт', 'thesis-ai-bridge')); ?></strong><small><?php echo esc_html((string)wp_parse_url(home_url('/'), PHP_URL_HOST)); ?></small></div>
                </div>
            </section>

            <div class="tai-top-status">
                <span class="tai-badge <?php echo $connected ? 'is-success' : 'is-danger'; ?>"><i></i><?php echo esc_html($connected ? __('AI-сервіс підключено', 'thesis-ai-bridge') : __('AI-сервіс не підключено', 'thesis-ai-bridge')); ?></span>
                <?php if ($agent_mode === 'mock') : ?><span class="tai-badge is-warning"><span class="dashicons dashicons-info-outline"></span><?php echo esc_html__('Демо-режим без OpenAI: тексти шаблонні', 'thesis-ai-bridge'); ?></span><?php endif; ?>
                <?php if ($connected && array_key_exists('stable_connection_tokens', $connection) && empty($connection['stable_connection_tokens'])) : ?>
                    <span class="tai-badge is-warning"><span class="dashicons dashicons-update"></span><?php echo esc_html__('Token auto-repair', 'thesis-ai-bridge'); ?></span>
                <?php endif; ?>
                <span class="tai-badge tai-badge-quiet"><?php echo esc_html('v' . THESIS_AI_BRIDGE_VERSION); ?></span>
                <details class="tai-connection-menu">
                    <summary><span class="dashicons dashicons-admin-links"></span><?php echo esc_html__('Підключення', 'thesis-ai-bridge'); ?></summary>
                    <div class="tai-popover">
                        <?php self::render_connection_controls($connected, $backend_url, $connection); ?>
                    </div>
                </details>
            </div>

            <?php self::render_journey($mode, $last_build); ?>
            <?php ob_start(); ?>
                <section class="tai-card tai-create-card">
                    <div class="tai-card-head"><div><h2><span class="dashicons dashicons-superhero"></span><?php echo esc_html__('Створити новий сайт', 'thesis-ai-bridge'); ?></h2><p><?php echo esc_html__('Розкажіть про бізнес, аудиторію і які сторінки потрібні. Чим конкретніше — тим кращий сайт.', 'thesis-ai-bridge'); ?></p></div></div>
                    <form id="thesis-ai-build-form" method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>">
                        <input type="hidden" name="action" value="<?php echo $connected ? 'thesis_ai_build' : 'thesis_ai_demo_build'; ?>">
                        <?php wp_nonce_field($connected ? 'thesis_ai_build' : 'thesis_ai_demo_build'); ?>
                        <div class="tai-prompt-wrap">
                            <textarea id="thesis-ai-prompt" name="website_prompt" maxlength="6000" placeholder="Наприклад: Створи сучасний сайт стоматологічної клініки українською. Потрібні Головна, Послуги, Лікарі, Про нас, Контакти та форма запису. Світлий дизайн, сині акценти, SEO." required><?php echo esc_textarea($prompt); ?></textarea>
                            <span id="thesis-ai-prompt-count" class="tai-counter"><?php echo esc_html((string)self::text_length($prompt)); ?>/6000</span>
                        </div>
                        <?php self::render_prompt_helpers((string)($brief['style'] ?? '')); ?>
                        <details class="tai-brief-panel" id="tai-brief-panel" <?php echo array_filter(array_diff_key($brief, ['media_mode' => 1, 'media_mode_v' => 1]), static fn($v) => (string)$v !== '' && (string)$v !== 'unsure') ? 'open' : ''; ?>>
                            <summary><span class="dashicons dashicons-admin-settings"></span><strong>Деталі бренду</strong><small>Необов'язково · кольори, фото, реальні факти</small></summary>
                            <div class="tai-brief-body">
                                <p class="tai-brief-intro">Промпту достатньо для старту. Заповнюйте лише те, що знаєте: AI сам створить композицію, але не повинен вигадувати факти про бізнес.</p>
                                <div class="tai-brief-grid">
                                    <label><span>Бренд</span><input type="text" name="brief_brand" maxlength="100" placeholder="Наприклад, Fortuna Nova" value="<?php echo esc_attr((string)($brief['brand'] ?? '')); ?>"></label>
                                    <label><span>Тип сайту</span><input type="text" name="brief_site_type" maxlength="100" placeholder="Магазин, портфоліо, послуги…" value="<?php echo esc_attr((string)($brief['site_type'] ?? '')); ?>"></label>
                                    <label><span>Цільова аудиторія</span><input type="text" name="brief_audience" maxlength="160" placeholder="Кому і для чого потрібен сайт" value="<?php echo esc_attr((string)($brief['audience'] ?? '')); ?>"></label>
                                    <label><span>Потрібні сторінки</span><input type="text" name="brief_pages" maxlength="220" placeholder="Головна, Магазин, Контакти" value="<?php echo esc_attr((string)($brief['pages'] ?? '')); ?>"></label>
                                    <label><span>Кількість товарів у майбутньому каталозі</span><input type="number" name="brief_product_count" min="0" max="1000" placeholder="Наприклад, 24" value="<?php echo esc_attr((string)($brief['product_count'] ?? '')); ?>"></label>
                                    <div class="tai-brief-wide tai-media-picker" role="group" aria-label="Головне фото для сайту"><strong>Головне фото для Hero</strong><p>Необов'язково. Обери власне фото з Медіафайлів WordPress — воно має пріоритет для головної сторінки. Зображення залишається звичайним редагованим віджетом Elementor.</p><div class="tai-media-picker-row"><input type="hidden" name="brief_hero_image_id" id="tai-hero-media-id" value="<?php echo esc_attr((string)($brief['hero_image_id'] ?? '')); ?>"><img id="tai-hero-media-thumb" alt="Обране головне фото" width="72" height="72" <?php if (!empty($brief['hero_image_id']) && wp_attachment_is_image((int)$brief['hero_image_id'])) : ?>src="<?php echo esc_url((string)wp_get_attachment_image_url((int)$brief['hero_image_id'], 'thumbnail')); ?>"<?php else : ?>hidden<?php endif; ?>><span id="tai-hero-media-selection"><?php echo !empty($brief['hero_image_id']) ? 'Обрано зображення #' . esc_html((string)$brief['hero_image_id']) : 'Фото не обрано'; ?></span><button type="button" class="button" id="tai-hero-media-select">Обрати фото</button><button type="button" class="button" id="tai-hero-media-clear">Прибрати</button></div></div>
                                    <div class="tai-brief-wide tai-media-picker" role="group" aria-label="Головне фото для сайту"><strong>Друге фото для Hero-колажу</strong><p>Необов'язково. Обери друге власне фото для асиметричного колажу. Якщо його немає, AI використає композицію з одним фото. Зображення залишається звичайним редагованим віджетом Elementor.</p><div class="tai-media-picker-row"><input type="hidden" name="brief_hero_secondary_image_id" id="tai-secondary-media-id" value="<?php echo esc_attr((string)($brief['hero_secondary_image_id'] ?? '')); ?>"><img id="tai-secondary-media-thumb" alt="Обране головне фото" width="72" height="72" <?php if (!empty($brief['hero_secondary_image_id']) && wp_attachment_is_image((int)$brief['hero_secondary_image_id'])) : ?>src="<?php echo esc_url((string)wp_get_attachment_image_url((int)$brief['hero_secondary_image_id'], 'thumbnail')); ?>"<?php else : ?>hidden<?php endif; ?>><span id="tai-secondary-media-selection"><?php echo !empty($brief['hero_secondary_image_id']) ? 'Обрано зображення #' . esc_html((string)$brief['hero_secondary_image_id']) : 'Фото не обрано'; ?></span><button type="button" class="button" id="tai-secondary-media-select">Обрати фото</button><button type="button" class="button" id="tai-secondary-media-clear">Прибрати</button></div></div>
                                    <label class="tai-brief-wide"><span>Реальні назви демотоварів (не більше 4)</span><textarea name="brief_products" rows="3" maxlength="480" placeholder="Асорті 16 цукерок&#10;Асорті 24 цукерки"><?php echo esc_textarea((string)($brief['products'] ?? '')); ?></textarea><small>Одна назва на рядок. Це створить лише чернетки товарів, без вигаданих цін, складу чи залишків. Якщо назв немає — залиш поле порожнім.</small></label>
                                    <div class="tai-brief-wide tai-media-choice"><strong>AI-зображення для сайту</strong><p>За замовчуванням AI сам створює ілюстративні зображення для кожної сторінки й секції, де немає власних фото: Hero, колекція, історія, кроки, FAQ, контакти, фінальна смуга. Ваше обране фото завжди має пріоритет. Зображення завантажуються в Медіафайли і лишаються звичайними віджетами Elementor — їх можна замінити. Це НЕ фотографії реальних товарів.</p><?php $media_mode = Thesis_AI_Cloud::brief_media_mode((array)$brief); ?><label><span>Режим зображень</span><select name="brief_media_mode"><option value="auto" <?php selected($media_mode, 'auto'); ?>>Автоматично: AI-зображення всюди, де немає власних фото (рекомендовано)</option><option value="reuse_only" <?php selected($media_mode, 'reuse_only'); ?>>Лише власні / наявні фотографії (без витрат на зображення)</option></select></label><small>Платно: до 10 зображень за запуск (окремо від бюджету текстових агентів). Потрібні OPENAI_API_KEY та ENABLE_IMAGE_GENERATION=true на Render — інакше сайт збудується без AI-зображень, з типографічною композицією.</small></div>
                                    <label><span>Власні зображення</span><select name="brief_assets"><option value="unsure" <?php selected((string)($brief['assets'] ?? 'unsure'), 'unsure'); ?>>Ще не визначено</option><option value="existing" <?php selected((string)($brief['assets'] ?? ''), 'existing'); ?>>Є в медіабібліотеці WordPress</option><option value="none" <?php selected((string)($brief['assets'] ?? ''), 'none'); ?>>Поки немає</option></select></label>
                                    <label><span>Візуальний характер</span><input type="text" name="brief_style" id="tai-brief-style" maxlength="160" placeholder="AI обирає сам або коротка творча підказка" value="<?php echo esc_attr((string)($brief['style'] ?? '')); ?>"></label>
                                    <label><span>Брендові кольори, за бажанням</span><input type="text" name="brief_colors" pattern="#[0-9a-fA-F]{6}(,\s*#[0-9a-fA-F]{6}){0,3}" placeholder="#35221D, #EACD9B" value="<?php echo esc_attr((string)($brief['colors'] ?? '')); ?>"><small>HEX, до чотирьох кольорів. Без заповнення палітру обирає AI.</small></label>
                                    <label class="tai-brief-wide"><span>Лише підтверджені факти</span><textarea name="brief_facts" rows="3" maxlength="480" placeholder="Наприклад, назви реальних товарів, підтверджені особливості виробництва, адреса — тільки якщо достовірно відома"><?php echo esc_textarea((string)($brief['facts'] ?? '')); ?></textarea></label>
                                </div>
                                <div class="tai-media-advice" role="note"><strong>Візуальна якість магазину</strong><p>Для ефектного магазину додайте в Медіафайли WordPress власні фото товарів і пакування до запуску. Власні фото мають пріоритет; там, де їх немає, AI створить ілюстративні зображення (не фото товарів). Якщо AI-зображення вимкнені — буде чесна типографічна композиція без псевдофото. Точну назву кожного демотовару вкажіть серед підтверджених фактів у форматі «Асорті 16 цукерок», «Асорті 24 цукерки». Кнопки та заголовки не перетворюються на товари.</p></div>
                                <div class="tai-brief-note"><span class="dashicons dashicons-info-outline"></span><span>Це не імпорт каталогу: поточний WooCommerce Builder може створювати лише обмежену кількість демо-чернеток за явними назвами. Фото товарів, ціни, склад та залишки треба підтвердити окремо. Сторінки залишаються Draft.</span></div>
                            </div>
                        </details>
                        <?php if ($connected) : ?>
                            <div class="tai-build-options">
                                <label class="tai-field"><span><?php echo esc_html__('Конструктор сторінок', 'thesis-ai-bridge'); ?></span><select id="thesis-ai-renderer" name="renderer"><option value="elementor" <?php selected($renderer, 'elementor'); ?>>Elementor Free</option><option value="gutenberg" <?php selected($renderer, 'gutenberg'); ?>>Gutenberg</option><option value="auto" <?php selected($renderer, 'auto'); ?>>Auto</option></select></label>
                                <div class="tai-checks">
                                    <label><input id="thesis-ai-allow-plugins" type="checkbox" name="allow_approved_plugins" value="1" <?php checked($allow_plugins); ?>><span><?php echo esc_html__('Дозволити встановити потрібні плагіни (Elementor, WooCommerce, Contact Form 7)', 'thesis-ai-bridge'); ?></span></label>
                                    <label><input id="thesis-ai-allow-setup" type="checkbox" name="allow_site_setup" value="1" <?php checked($allow_setup); ?>><span><?php echo esc_html__('Дозволити налаштувати тему, меню, головну сторінку і SEO', 'thesis-ai-bridge'); ?></span></label>
                                </div>
                            </div>
                        <?php endif; ?>
                        <div class="tai-actions">
                            <button type="submit" class="button button-primary tai-primary" <?php disabled(!empty($active_build['job_id'])); ?>><span class="dashicons dashicons-superhero"></span><?php echo esc_html($connected ? (!empty($active_build['job_id']) ? __('Сайт уже створюється…', 'thesis-ai-bridge') : __('Створити сайт', 'thesis-ai-bridge')) : __('Спробувати локальне демо', 'thesis-ai-bridge')); ?><span class="dashicons dashicons-arrow-right-alt2"></span></button>
                            <?php if ($connected) : ?><button type="button" class="button tai-secondary" id="thesis-ai-preflight"><span class="dashicons dashicons-search"></span><?php echo esc_html__('Перевірити готовність', 'thesis-ai-bridge'); ?></button><?php endif; ?>
                            <span id="thesis-ai-autosave" class="tai-autosave"><?php echo esc_html__('Чернетка зберігається автоматично', 'thesis-ai-bridge'); ?></span>
                        </div>
                    </form>
                    <?php if ($preflight) : ?><div class="tai-preflight" id="thesis-ai-preflight-result"><strong><?php echo esc_html__('Перевірка готовності:', 'thesis-ai-bridge'); ?></strong> <?php echo esc_html(sprintf(__('%1$d сторінок · %2$d плагінів · %3$d фото в Медіатеці', 'thesis-ai-bridge'), (int)($preflight['pages'] ?? 0), (int)($preflight['plugins'] ?? 0), (int)($preflight['image_count'] ?? 0))); ?></div><?php else : ?><div class="tai-preflight" id="thesis-ai-preflight-result" hidden></div><?php endif; ?>
                </section>
            <?php $block_create = (string)ob_get_clean(); ob_start(); ?>

                <section class="tai-card tai-process-card <?php echo !empty($active_build['job_id']) ? 'is-running' : ''; ?>" id="thesis-ai-process">
                    <div class="tai-card-head"><div><h2><span class="dashicons dashicons-update"></span><?php echo esc_html__('Створюємо ваш сайт', 'thesis-ai-bridge'); ?></h2><p><?php echo esc_html__('Можна закрити вкладку — робота продовжиться у фоні, прогрес збережеться.', 'thesis-ai-bridge'); ?></p></div><span class="tai-status-pill" id="thesis-ai-build-pill"><?php echo esc_html(!empty($active_build['job_id']) ? __('У процесі', 'thesis-ai-bridge') : (($last_build['status'] ?? '') === 'passed' ? __('Завершено', 'thesis-ai-bridge') : __('Готово', 'thesis-ai-bridge'))); ?></span></div>
                    <?php self::render_steps($stage); ?>
                    <div class="tai-progress-row"><div class="tai-progress"><span id="thesis-ai-progress-bar" style="width:<?php echo esc_attr((string)$progress); ?>%"></span></div><strong id="thesis-ai-progress-number"><?php echo esc_html((string)$progress); ?>%</strong></div>
                    <div class="tai-process-note"><span class="dashicons dashicons-lightbulb"></span><div><strong id="thesis-ai-build-stage"><?php echo esc_html(self::stage_label($stage)); ?></strong><p id="thesis-ai-build-detail"><?php echo esc_html($detail); ?></p></div></div>
                    <div id="thesis-ai-build-error" class="tai-inline-error" <?php echo empty($active_build['last_error']) ? 'hidden' : ''; ?>><?php echo esc_html((string)($active_build['last_error'] ?? '')); ?></div>
                    <div class="tai-run-meta">
                        <span><small><?php echo esc_html__('Запуск', 'thesis-ai-bridge'); ?></small><strong><?php echo esc_html(self::short_id((string)($active_build['job_id'] ?? ($last_build['run_id'] ?? '—')))); ?></strong></span>
                        <span><small><?php echo esc_html__('Токени', 'thesis-ai-bridge'); ?></small><strong id="thesis-ai-token-count"><?php echo esc_html(number_format_i18n((int)($last_build['usage']['total_tokens'] ?? 0))); ?></strong></span>
                        <span><small><?php echo esc_html__('Виправлень', 'thesis-ai-bridge'); ?></small><strong><?php echo esc_html((string)($active_build['repair_attempts'] ?? ($last_build['repair_attempts'] ?? 0))); ?></strong></span>
                    </div>
                </section>
            <?php $block_process = (string)ob_get_clean(); ob_start(); ?>
                <section class="tai-card tai-pages-card">
                    <div class="tai-card-head compact"><div><h2><span class="dashicons dashicons-media-document"></span><?php echo esc_html__('Сторінки сайту', 'thesis-ai-bridge'); ?></h2><p><?php echo esc_html__('З’являться, щойно архітектор складе план', 'thesis-ai-bridge'); ?></p></div></div>
                    <ul id="thesis-ai-planned-pages" class="tai-page-list">
                        <?php if ($planned_pages) : ?>
                            <?php foreach ($planned_pages as $page) : ?><li><span class="tai-checkmark">✓</span><span><?php echo esc_html($page); ?></span></li><?php endforeach; ?>
                        <?php else : ?>
                            <li class="tai-page-placeholder"><span class="dashicons dashicons-clock"></span><span><?php echo esc_html__('План сторінок з’явиться за хвилину.', 'thesis-ai-bridge'); ?></span></li>
                        <?php endif; ?>
                    </ul>
                </section>
            <?php $block_pages = (string)ob_get_clean(); ob_start(); ?>
                <section class="tai-card tai-agents-card">
                    <div class="tai-card-head compact"><div><h2><span class="dashicons dashicons-groups"></span><?php echo esc_html__('AI агенти', 'thesis-ai-bridge'); ?></h2><p><?php echo esc_html__('Кожен агент відповідає за свою частину роботи', 'thesis-ai-bridge'); ?></p></div></div>
                    <div class="tai-agents" id="thesis-ai-agents">
                        <?php self::agent_card('orchestrator', '🤖', __('Оркестратор', 'thesis-ai-bridge'), __('Планує процес і координує агентів', 'thesis-ai-bridge'), $stage); ?>
                        <?php self::agent_card('architect', '◫', __('Архітектор', 'thesis-ai-bridge'), __('Сторінки, функції сайту і потрібні плагіни', 'thesis-ai-bridge'), $stage); ?>
                        <?php self::agent_card('design', '✦', __('Контент / SEO / UX', 'thesis-ai-bridge'), __('Створює структуру, тексти, дизайн і SEO', 'thesis-ai-bridge'), $stage); ?>
                        <?php self::agent_card('builder', '⚙', __('WordPress агент', 'thesis-ai-bridge'), __('Збирає сторінки в Elementor безпечними діями', 'thesis-ai-bridge'), $stage); ?>
                        <?php self::agent_card('quality', '◆', __('QA / Безпека', 'thesis-ai-bridge'), __('Перевіряє результат і виправляє помилки', 'thesis-ai-bridge'), $stage); ?>
                    </div>
                </section>
            <?php $block_agents = (string)ob_get_clean(); ob_start(); ?>
                <section class="tai-card tai-activity-card">
                    <div class="tai-card-head compact"><div><h2><span class="dashicons dashicons-clock"></span><?php echo esc_html__('Останні дії', 'thesis-ai-bridge'); ?></h2><p><?php echo esc_html__('Що відбувається зараз', 'thesis-ai-bridge'); ?></p></div></div>
                    <div class="tai-events" id="thesis-ai-events"><?php self::render_events($events); ?></div>
                </section>
            <?php $block_activity = (string)ob_get_clean(); ob_start(); ?>
                <section class="tai-card tai-result-card">
                    <?php self::render_result_summary($last_build); ?>
                </section>
            <?php $block_result = (string)ob_get_clean(); ?>

            <?php // phpcs:disable WordPress.Security.EscapeOutput -- blocks above are escaped at render time.
            if ($mode === 'onboard') : ?>
                <?php self::render_onboarding($backend_url); ?>
                <details class="tai-card tai-fold"><summary><span class="dashicons dashicons-visibility"></span><?php echo esc_html__('Спробувати локальне демо без підключення', 'thesis-ai-bridge'); ?></summary><div class="tai-fold-body"><?php echo $block_create; ?></div></details>
            <?php elseif ($mode === 'running') : ?>
                <div class="tai-running-grid"><?php echo $block_process; ?><div class="tai-stack"><?php echo $block_pages; ?><?php echo $block_activity; ?></div></div>
                <details class="tai-card tai-fold"><summary><span class="dashicons dashicons-groups"></span><?php echo esc_html__('Як працюють п’ять AI-агентів', 'thesis-ai-bridge'); ?></summary><div class="tai-fold-body"><?php echo $block_agents; ?></div></details>
            <?php elseif ($mode === 'ready') : ?>
                <?php self::render_site_hero($last_build); ?>
                <?php self::render_edit_card(true, (array)$active_build); ?>
                <div class="tai-two"><?php echo $block_result; ?><?php Thesis_AI_Site_Chrome::render_admin_card(); ?></div>
                <details class="tai-card tai-fold tai-rebuild"><summary><span class="dashicons dashicons-update"></span><?php echo esc_html__('Створити сайт заново з іншим описом', 'thesis-ai-bridge'); ?><small><?php echo esc_html__('Нова збірка замінить AI-чернетки; правку словами після неї скасувати не можна', 'thesis-ai-bridge'); ?></small></summary><div class="tai-fold-body"><?php echo $block_create; ?></div></details>
            <?php else : ?>
                <div class="tai-create-grid"><?php echo $block_create; ?><?php self::render_how_it_works(); ?></div>
            <?php endif; ?>

            <details class="tai-card tai-fold tai-tech"><summary><span class="dashicons dashicons-admin-tools"></span><?php echo esc_html__('Технічні деталі', 'thesis-ai-bridge'); ?><small><?php echo esc_html__('Агенти, журнал, історія запусків, діагностика', 'thesis-ai-bridge'); ?></small></summary><div class="tai-fold-body">
                <?php if ($mode !== 'running') : ?><div class="tai-two"><?php echo $block_process; ?><?php echo $block_activity; ?></div><?php echo $block_agents; ?><?php endif; ?>
                <?php if ($mode !== 'ready') : ?><?php echo $block_result; ?><?php endif; ?>
                <?php if ($agent_mode !== '' || $model !== '') : ?><p class="tai-tech-line"><?php echo esc_html(sprintf(__('Режим агентів: %1$s · модель: %2$s', 'thesis-ai-bridge'), $agent_mode ?: '—', $model ?: '—')); ?></p><?php endif; ?>
                <?php self::render_history($history); ?>
                <?php self::render_advanced($settings, $status); ?>
            </div></details>
            <?php // phpcs:enable ?>
        </div>
        <?php
    }

    /** v0.17: one journey for the owner instead of a developer dashboard. */
    private static function render_journey(string $mode, array $last_build): void {
        $published = !empty($last_build['published_at']);
        $current = ['onboard' => 0, 'create' => 1, 'running' => 2, 'ready' => $published ? 4 : 3][$mode] ?? 0;
        $steps = [__('Підключення', 'thesis-ai-bridge'), __('Опис сайту', 'thesis-ai-bridge'), __('AI створює', 'thesis-ai-bridge'),
            __('Перевірка й публікація', 'thesis-ai-bridge'), __('Правки словами', 'thesis-ai-bridge')];
        echo '<ol class="tai-journey" aria-label="' . esc_attr__('Етапи', 'thesis-ai-bridge') . '">';
        foreach ($steps as $i => $label) {
            $state = $i < $current ? 'done' : ($i === $current ? 'current' : 'next');
            echo '<li class="is-' . esc_attr($state) . '"' . ($state === 'current' ? ' aria-current="step"' : '') . '><span>' . ($state === 'done' ? '✓' : esc_html((string)($i + 1))) . '</span>' . esc_html($label) . '</li>';
        }
        echo '</ol>';
    }

    private static function render_onboarding(string $backend_url): void {
        echo '<section class="tai-card tai-onboard"><div class="tai-onboard-copy"><span class="tai-kicker">' . esc_html__('Крок 1 із 5', 'thesis-ai-bridge') . '</span>'
            . '<h2>' . esc_html__('Підключіть AI-сервіс — і за 5–10 хвилин отримаєте готовий сайт', 'thesis-ai-bridge') . '</h2><ul class="tai-ticks">'
            . '<li>' . esc_html__('Сторінки, тексти, дизайн і AI-зображення під ваш бізнес', 'thesis-ai-bridge') . '</li>'
            . '<li>' . esc_html__('Звичайні сторінки Elementor — усе можна редагувати вручну', 'thesis-ai-bridge') . '</li>'
            . '<li>' . esc_html__('Спершу чернетки: нічого не публікується без вашої згоди', 'thesis-ai-bridge') . '</li>'
            . '<li>' . esc_html__('AI не вигадує цін, адрес, відгуків і фактів про бізнес', 'thesis-ai-bridge') . '</li></ul></div>'
            . '<div class="tai-onboard-form"><h3>' . esc_html__('Адреса AI-сервісу', 'thesis-ai-bridge') . '</h3><p>' . esc_html__('Її дає адміністратор backend (Render). Ключі OpenAI на сайті не зберігаються.', 'thesis-ai-bridge') . '</p>';
        self::render_connection_controls(false, $backend_url, []);
        echo '</div></section>';
    }

    private static function render_how_it_works(): void {
        $items = [
            ['dashicons-format-chat', __('Ви описуєте', 'thesis-ai-bridge'), __('Бізнес, аудиторію, сторінки. Можна одним абзацом.', 'thesis-ai-bridge')],
            ['dashicons-art', __('AI проєктує', 'thesis-ai-bridge'), __('Арт-директор обирає напрям, пише тексти, генерує зображення.', 'thesis-ai-bridge')],
            ['dashicons-visibility', __('AI перевіряє', 'thesis-ai-bridge'), __('Рендерить сторінки, оцінює дизайн і сам виправляє слабкі місця.', 'thesis-ai-bridge')],
            ['dashicons-edit-large', __('Ви доводите', 'thesis-ai-bridge'), __('Публікуєте, а дрібниці змінюєте словами або в Elementor.', 'thesis-ai-bridge')],
        ];
        echo '<aside class="tai-card tai-how"><h2>' . esc_html__('Як це працює', 'thesis-ai-bridge') . '</h2><ol>';
        foreach ($items as [$icon, $title, $text]) {
            echo '<li><span class="dashicons ' . esc_attr($icon) . '"></span><div><strong>' . esc_html($title) . '</strong><p>' . esc_html($text) . '</p></div></li>';
        }
        echo '</ol><p class="tai-how-note">' . esc_html__('Зазвичай 5–10 хвилин. Можна закрити вкладку — збірка продовжиться.', 'thesis-ai-bridge') . '</p></aside>';
    }

    private static function render_prompt_helpers(string $style): void {
        $ideas = [
            'Кав’ярня' => 'Сайт кав’ярні specialty-кави у Львові українською: Головна, Меню, Про нас, Контакти. Атмосфера тепла й затишна, акцент на зернах власного обсмаження та сніданках.',
            'Стоматологія' => 'Сайт стоматологічної клініки українською: Головна, Послуги, Лікарі, Про клініку, Контакти з формою запису. Спокійний преміальний дизайн, довіра й турбота.',
            'Магазин' => 'Інтернет-магазин подарункових наборів шоколадних цукерок ручної роботи українською: Головна, Магазин, Про нас, Контакти. Теплий преміальний дизайн.',
            'Фотограф' => 'Портфоліо весільного фотографа українською: Головна з великими фото, Портфоліо, Послуги та пакети, Про мене, Контакти. Редакційний, повітряний дизайн.',
            'Юрист' => 'Сайт адвокатського бюро українською: Головна, Практики, Команда, Про бюро, Контакти з формою консультації. Стриманий, солідний дизайн.',
        ];
        $moods = ['Теплий преміальний', 'Чистий мінімалізм', 'Сміливий і яскравий', 'Редакційний журнал', 'Темний розкішний', 'Природний, світлий'];
        echo '<div class="tai-helpers"><div class="tai-helper-row"><span>' . esc_html__('Приклади:', 'thesis-ai-bridge') . '</span>';
        foreach ($ideas as $label => $text) {
            echo '<button type="button" class="tai-chip" data-prompt-example="' . esc_attr($text) . '">' . esc_html($label) . '</button>';
        }
        echo '</div><div class="tai-helper-row"><span>' . esc_html__('Настрій дизайну:', 'thesis-ai-bridge') . '</span>';
        echo '<button type="button" class="tai-chip tai-mood' . ($style === '' ? ' is-on' : '') . '" data-mood="">' . esc_html__('AI обере сам', 'thesis-ai-bridge') . '</button>';
        foreach ($moods as $mood) {
            echo '<button type="button" class="tai-chip tai-mood' . ($style === $mood ? ' is-on' : '') . '" data-mood="' . esc_attr($mood) . '">' . esc_html($mood) . '</button>';
        }
        echo '</div></div>';
    }

    /** "Your site" — the first thing an owner sees after a build. */
    private static function render_site_hero(array $build): void {
        $passed = ($build['status'] ?? '') === 'passed';
        $pages = array_values(array_filter((array)($build['pages'] ?? []), 'is_array'));
        $published_count = count(array_filter($pages, static fn($p): bool => ($p['status'] ?? '') === 'publish'));
        $all_published = $pages && $published_count === count($pages);
        $review = (array)($build['visual_review'] ?? []);
        $score = isset($review['score_after']) ? (float)$review['score_after'] : (isset($review['score_before']) ? (float)$review['score_before'] : null);
        $title = $all_published ? __('Ваш сайт опубліковано', 'thesis-ai-bridge')
            : ($passed ? __('Ваш сайт готовий — перегляньте чернетки', 'thesis-ai-bridge') : __('Сайт зібрано, але є зауваження', 'thesis-ai-bridge'));
        $lead = $all_published ? __('Змінюйте його словами нижче або вручну в Elementor.', 'thesis-ai-bridge')
            : __('Сторінки поки чернетки й не видимі відвідувачам. Перегляньте їх, а коли все влаштовує — опублікуйте.', 'thesis-ai-bridge');
        echo '<section class="tai-card tai-site-hero ' . ($passed ? 'is-passed' : 'is-warning') . '"><div class="tai-site-hero-head"><div>';
        echo '<span class="tai-kicker">' . esc_html($all_published ? __('Опубліковано', 'thesis-ai-bridge') : __('Чернетка', 'thesis-ai-bridge')) . '</span>';
        $style_name = (string)(((array)($review['art_direction'] ?? []))['name'] ?? '');
        echo '<h2>' . esc_html($title) . '</h2><p>' . esc_html($lead) . '</p>';
        if ($style_name !== '') {
            echo '<p class="tai-style-line"><span>' . esc_html__('Стиль сайту:', 'thesis-ai-bridge') . '</span> <strong>' . esc_html($style_name) . '</strong></p>';
        }
        if (class_exists('Thesis_AI_Storefront')) {
            $leads = Thesis_AI_Storefront::lead_stats();
            echo '<p class="tai-style-line"><span>' . esc_html__('Заявки з форми:', 'thesis-ai-bridge') . '</span> <a href="' . esc_url($leads['list_url']) . '"><strong>' . esc_html((string)$leads['total']) . '</strong></a></p>';
            if ($leads['mail_failed_at'] !== '') {
                echo '<p class="tai-mail-warning">' . esc_html__('Хостинг не зміг надіслати лист про заявку. Заявки не губляться — вони зберігаються тут, у «Заявках». Щоб отримувати їх на пошту, налаштуйте плагін WP Mail SMTP.', 'thesis-ai-bridge') . '</p>';
            }
        }
        echo '</div><div class="tai-site-hero-stats">';
        if ($score !== null) {
            echo '<div class="tai-score"><strong>' . esc_html(number_format($score, 1)) . '</strong><small>' . esc_html__('оцінка дизайну /10', 'thesis-ai-bridge') . '</small></div>';
        }
        echo '<div><strong>' . esc_html((string)count($pages)) . '</strong><small>' . esc_html__('сторінок', 'thesis-ai-bridge') . '</small></div>';
        if (!empty($build['duration_seconds'])) {
            echo '<div><strong>' . esc_html(self::format_duration((int)$build['duration_seconds'])) . '</strong><small>' . esc_html__('на збірку', 'thesis-ai-bridge') . '</small></div>';
        }
        echo '</div></div><div class="tai-page-tiles">';
        foreach ($pages as $page) {
            $id = (int)($page['id'] ?? 0);
            $is_live = ($page['status'] ?? '') === 'publish';
            $view = (string)($page['url'] ?? '');
            if ($view !== '' && !$is_live && $id > 0) {
                $view = add_query_arg(['page_id' => $id, 'preview' => 'true'], home_url('/'));
            }
            $edit = (string)($page['edit_url'] ?? ($id > 0 ? (string)(get_edit_post_link($id) ?: '') : ''));
            echo '<article class="tai-page-tile"><div class="tai-page-thumb" aria-hidden="true"><i></i><i></i><i></i></div><div class="tai-page-meta"><strong>'
                . esc_html((string)($page['title'] ?? $page['slug'] ?? '')) . '</strong><span class="tai-chip-status ' . ($is_live ? 'is-live' : '') . '">'
                . esc_html($is_live ? __('Опубліковано', 'thesis-ai-bridge') : __('Чернетка', 'thesis-ai-bridge')) . '</span></div><div class="tai-page-actions">';
            if ($view !== '') { echo '<a class="button" href="' . esc_url($view) . '" target="_blank" rel="noopener">' . esc_html__('Переглянути', 'thesis-ai-bridge') . '</a>'; }
            if ($edit !== '') { echo '<a class="button-link" href="' . esc_url($edit) . '">' . esc_html__('Elementor', 'thesis-ai-bridge') . ' →</a>'; }
            echo '</div></article>';
        }
        echo '</div><div class="tai-site-hero-actions">';
        if ($passed && empty($build['published_at']) && $pages && !$all_published) {
            echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '" onsubmit="return confirm(\'' . esc_js(__('Опублікувати всі AI-сторінки? Вони стануть видимі відвідувачам.', 'thesis-ai-bridge')) . '\');"><input type="hidden" name="action" value="thesis_ai_publish_build">';
            wp_nonce_field('thesis_ai_publish_build');
            echo '<button class="button button-primary tai-primary"><span class="dashicons dashicons-megaphone"></span>' . esc_html__('Опублікувати сайт', 'thesis-ai-bridge') . '</button></form>';
        }
        echo '<a class="button tai-secondary" href="#thesis-ai-edits"><span class="dashicons dashicons-edit-large"></span>' . esc_html__('Змінити словами', 'thesis-ai-bridge') . '</a>';
        echo '<p class="tai-check-hint">' . esc_html__('Перед публікацією перевірте на телефоні: реальні ціни, контакти, склад, фото товарів. AI не вигадує цих фактів — де їх немає, стоять нейтральні формулювання.', 'thesis-ai-bridge') . '</p>';
        echo '</div></section>';
    }

    private static function render_connection_controls(bool $connected, string $backend_url, array $connection): void {
        if ($connected) {
            echo '<p><strong>' . esc_html__('Підключено', 'thesis-ai-bridge') . '</strong><br><small>' . esc_html((string)($connection['backend_url'] ?? '')) . '</small></p>';
            echo '<div class="tai-inline-actions">';
            echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="thesis_ai_check">';
            wp_nonce_field('thesis_ai_check');
            submit_button(__('Перевірити', 'thesis-ai-bridge'), 'secondary small', 'submit', false);
            echo '</form>';
            echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="thesis_ai_disconnect">';
            wp_nonce_field('thesis_ai_disconnect');
            submit_button(__('Відключити', 'thesis-ai-bridge'), 'link-delete small', 'submit', false);
            echo '</form></div>';
            return;
        }
        echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="thesis_ai_connect">';
        wp_nonce_field('thesis_ai_connect');
        echo '<label><strong>' . esc_html__('Адреса AI-сервісу', 'thesis-ai-bridge') . '</strong><input type="url" name="backend_url" value="' . esc_attr($backend_url) . '" placeholder="https://...onrender.com" required></label>';
        submit_button(__('Підключити', 'thesis-ai-bridge'), 'primary', 'submit', false);
        echo '</form>';
    }

    private static function render_steps(string $stage): void {
        $steps = [
            ['key' => 'analysis', 'label' => __('Аналіз запиту', 'thesis-ai-bridge')],
            ['key' => 'content', 'label' => __('Структура та контент', 'thesis-ai-bridge')],
            ['key' => 'plan', 'label' => __('План WordPress', 'thesis-ai-bridge')],
            ['key' => 'build', 'label' => __('Створення сайту', 'thesis-ai-bridge')],
            ['key' => 'qa', 'label' => __('Фінальні перевірки', 'thesis-ai-bridge')],
        ];
        $current = self::step_index($stage);
        echo '<ol class="tai-steps" id="thesis-ai-steps">';
        foreach ($steps as $index => $step) {
            $state = $index < $current ? 'done' : ($index === $current ? 'active' : 'waiting');
            echo '<li data-step="' . esc_attr($step['key']) . '" class="' . esc_attr($state) . '"><span>' . ($state === 'done' ? '✓' : (string)($index + 1)) . '</span><strong>' . esc_html($step['label']) . '</strong></li>';
        }
        echo '</ol>';
    }

    private static function agent_card(string $key, string $icon, string $title, string $description, string $stage): void {
        $state = self::agent_state($key, $stage);
        $label = $state === 'done' ? __('Готово', 'thesis-ai-bridge') : ($state === 'active' ? __('Працює', 'thesis-ai-bridge') : __('Очікує', 'thesis-ai-bridge'));
        echo '<article class="tai-agent ' . esc_attr($state) . '" data-agent="' . esc_attr($key) . '"><div class="tai-agent-icon">' . esc_html($icon) . '</div><div class="tai-agent-copy"><strong>' . esc_html($title) . '</strong><p>' . esc_html($description) . '</p><span>' . esc_html($label) . '</span></div></article>';
    }

    private static function render_events(array $events): void {
        if (!$events) {
            echo '<div class="tai-empty">' . esc_html__('Подій ще немає. Запустіть build або preflight.', 'thesis-ai-bridge') . '</div>';
            return;
        }
        foreach (array_slice($events, 0, 12) as $event) {
            if (!is_array($event)) { continue; }
            $type = in_array((string)($event['type'] ?? ''), ['info', 'success', 'warning', 'error'], true) ? (string)$event['type'] : 'info';
            echo '<div class="tai-event ' . esc_attr($type) . '"><time>' . esc_html(self::format_time((string)($event['time'] ?? ''))) . '</time><span class="tai-event-dot"></span><span class="tai-event-type">' . esc_html(strtoupper($type)) . '</span><p>' . esc_html((string)($event['message'] ?? '')) . '</p></div>';
        }
    }

    private static function render_result_summary(array $build): void {
        echo '<div class="tai-card-head compact"><div><h2><span class="dashicons dashicons-yes-alt"></span>' . esc_html__('Звіт про якість', 'thesis-ai-bridge') . '</h2><p>' . esc_html__('Що перевірили агенти після збірки', 'thesis-ai-bridge') . '</p></div></div>';
        if (!$build) {
            echo '<div class="tai-empty">' . esc_html__('Ще не було жодної збірки.', 'thesis-ai-bridge') . '</div>';
            return;
        }
        $passed = (string)($build['status'] ?? '') === 'passed';
        $pages = (array)($build['pages'] ?? []);
        $plugins = (array)($build['plugins'] ?? []);
        $themes = (array)($build['themes'] ?? []);
        $usage = (array)($build['usage'] ?? []);
        echo '<div class="tai-result-status ' . ($passed ? 'success' : 'failed') . '"><span>' . ($passed ? '✓' : '!') . '</span><div><strong>' . esc_html($passed ? __('Завершено успішно', 'thesis-ai-bridge') : __('Потрібна увага', 'thesis-ai-bridge')) . '</strong><p>' . esc_html((string)(($build['quality_summary'] ?? '') ?: __('Результат збережено.', 'thesis-ai-bridge'))) . '</p></div></div>';
        if (!empty($build['pages'])) {
            echo '<div class="tai-preflight">' . esc_html__('Нові сторінки залишаються чернетками. Поки ви не перевірите й не опублікуєте їх, публічна головна сторінка може залишатися без змін.', 'thesis-ai-bridge') . '</div>';
        }
        $estimated_cost = (float)($usage['estimated_cost_usd'] ?? 0);
        echo '<div class="tai-metrics"><div><strong>' . esc_html((string)count($pages)) . '</strong><small>' . esc_html__('Сторінки', 'thesis-ai-bridge') . '</small></div><div><strong>' . esc_html((string)count($plugins)) . '</strong><small>' . esc_html__('Плагіни', 'thesis-ai-bridge') . '</small></div><div><strong>' . esc_html(number_format_i18n((int)($usage['total_tokens'] ?? 0))) . '</strong><small>' . esc_html__('Токени', 'thesis-ai-bridge') . '</small></div><div><strong>$' . esc_html(number_format($estimated_cost, 3, '.', '')) . '</strong><small>' . esc_html__('Вартість API', 'thesis-ai-bridge') . '</small></div></div>';
        if ($pages) {
            echo '<div class="tai-mini-list">';
            foreach (array_slice($pages, 0, 6) as $page) {
                if (!is_array($page)) { continue; }
                $title = (string)($page['title'] ?? ($page['slug'] ?? 'Page'));
                $edit_url = !empty($page['edit_url']) ? (string)$page['edit_url'] : (!empty($page['id']) ? (string)(get_edit_post_link((int)$page['id']) ?: '') : '');
                echo '<div><span>✓</span><strong>' . esc_html($title) . '</strong>' . ($edit_url !== '' ? '<a href="' . esc_url($edit_url) . '">' . esc_html__('Редагувати', 'thesis-ai-bridge') . '</a>' : '') . '</div>';
            }
            echo '</div>';
        }
        if ($passed && $pages) {
            echo '<div class="tai-review-next"><strong>Перед публікацією перевірте</strong><ul><li>Сторінки у редакторі Elementor і на телефоні: заголовки, відступи, посилання</li><li>Реальні зображення, ціни, характеристики, алергени та контакти</li><li>WooCommerce: каталог, кошик, доставка й оплата — якщо потрібні</li></ul><small>Автоматична перевірка не замінює вашого погляду: відкрийте сторінки на телефоні перед публікацією.</small></div>';
        }
        // v0.17: publishing lives in the "Ваш сайт" hero card.
        self::render_visual_review((array)($build['visual_review'] ?? []));
        $brief = (array)($build['project_brief'] ?? []);
        $architecture = (array)($build['architecture'] ?? []);
        $capabilities = (array)($build['capability_resolutions'] ?? []);
        if ($brief || $architecture || $capabilities) {
            echo '<details class="tai-diagnostics"><summary>' . esc_html__('Артефакти агентів', 'thesis-ai-bridge') . '</summary>';
            if ($brief) {
                echo '<p><strong>' . esc_html__('ProjectBrief:', 'thesis-ai-bridge') . '</strong> ' . esc_html((string)($brief['site_type'] ?? '')) . ' · ' . esc_html((string)($brief['primary_goal'] ?? '')) . '</p>';
            }
            if (!empty($architecture['pages']) && is_array($architecture['pages'])) {
                $labels = [];
                foreach ($architecture['pages'] as $p) { if (is_array($p)) { $labels[] = (string)($p['name'] ?? $p['slug'] ?? ''); } }
                echo '<p><strong>' . esc_html__('Архітектура:', 'thesis-ai-bridge') . '</strong> ' . esc_html(implode(' → ', array_filter($labels))) . '</p>';
            }
            if ($capabilities) {
                $labels = [];
                foreach ($capabilities as $c) { if (is_array($c)) { $labels[] = (string)($c['capability'] ?? '') . ':' . (string)($c['action'] ?? ''); } }
                echo '<p><strong>' . esc_html__('Capabilities:', 'thesis-ai-bridge') . '</strong> ' . esc_html(implode(', ', array_filter($labels))) . '</p>';
            }
            echo '</details>';
        }
        $issues = (array)($build['issues'] ?? []);
        $failed_actions = (array)($build['failed_actions'] ?? []);
        if ($issues || $failed_actions) {
            echo '<details class="tai-diagnostics"><summary>' . esc_html__('Діагностика проблем', 'thesis-ai-bridge') . ' (' . esc_html((string)(count($issues) + count($failed_actions))) . ')</summary>';
            foreach ($issues as $issue) {
                if (!is_array($issue)) { continue; }
                echo '<p><strong>' . esc_html((string)($issue['severity'] ?? '')) . '</strong> · ' . esc_html((string)($issue['description'] ?? '')) . '</p>';
            }
            foreach ($failed_actions as $failed) {
                if (!is_array($failed)) { continue; }
                echo '<p><code>' . esc_html(str_replace('thesis-ai-bridge/', '', (string)($failed['ability'] ?? ''))) . '</code><br>' . esc_html((string)($failed['error'] ?? 'Unknown error')) . '</p>';
            }
            echo '</details>';
        }
    }

    /** v0.15: what the AI art director saw and changed (data only, escaped). */
    private static function render_visual_review(array $review): void {
        if (!$review) { return; }
        $status = (string)($review['status'] ?? '');
        echo '<div class="tai-visual-review"><strong>Перевірка дизайну по скриншотах</strong>';
        if ($status !== 'done') {
            $reason = (string)($review['reason'] ?? '');
            echo '<p>' . esc_html($status === 'skipped' ? 'Вимкнено.' : 'Не виконано: ' . $reason) . '</p></div>';
            return;
        }
        $who = ($review['reviewer'] ?? '') === 'ai' ? 'AI-арт-директор' : 'автоматичні вимірювання';
        $before = isset($review['score_before']) ? (float)$review['score_before'] : null;
        $after = isset($review['score_after']) ? (float)$review['score_after'] : null;
        if ($before !== null) {
            echo '<p>Оцінка (' . esc_html($who) . '): <b>' . esc_html(number_format($before, 1)) . '</b>'
                . ($after !== null && abs($after - $before) > 0.05 ? ' → <b>' . esc_html(number_format($after, 1)) . '</b>' : '') . ' / 10</p>';
        }
        if (!empty($review['summary_after'])) { echo '<p>' . esc_html((string)$review['summary_after']) . '</p>'; }
        $labels = ['set_tone' => 'фон секції', 'set_presentation' => 'вигляд карток', 'set_emphasis' => 'розмір заголовка',
            'set_spacing' => 'відступи', 'set_alignment' => 'вирівнювання', 'set_columns' => 'кількість колонок',
            'set_hero_scene' => 'композиція Hero', 'shorten_heading' => 'коротший заголовок', 'shorten_body' => 'коротший текст'];
        $fixes = [];
        foreach ((array)($review['rounds'] ?? []) as $round) {
            if (!is_array($round) || empty($round['kept'])) { continue; }
            foreach ((array)($round['applied'] ?? []) as $op) {
                if (!is_array($op)) { continue; }
                $fixes[] = 'секція ' . ((int)($op['section_index'] ?? 0) + 1) . ': ' . ($labels[(string)($op['op'] ?? '')] ?? 'зміна');
            }
        }
        if ($fixes) {
            echo '<p>Виправлено автоматично:</p><ul>';
            foreach (array_slice($fixes, 0, 8) as $fix) { echo '<li>' . esc_html($fix) . '</li>'; }
            echo '</ul>';
        }
        $issues = array_filter((array)($review['issues_after'] ?? []), 'is_array');
        if ($issues) {
            echo '<details><summary>Зауваження, які варто перевірити вручну (' . esc_html((string)count($issues)) . ')</summary><ul>';
            foreach (array_slice($issues, 0, 10) as $issue) {
                $where = (int)($issue['section_index'] ?? -1) >= 0 ? 'секція ' . ((int)$issue['section_index'] + 1) . ': ' : '';
                echo '<li>' . esc_html($where . (string)($issue['problem'] ?? '')) . '</li>';
            }
            echo '</ul></details>';
        }
        echo '<small>Оцінка зроблена по синтетичному рендеру сторінки до завантаження у WordPress; фото — заглушки.</small></div>';
    }

    private static function render_history(array $history): void {
        echo '<section class="tai-card tai-history"><div class="tai-card-head compact"><div><h2><span class="dashicons dashicons-backup"></span>' . esc_html__('Історія запусків', 'thesis-ai-bridge') . '</h2><p>' . esc_html__('Історія зберігається локально у WordPress', 'thesis-ai-bridge') . '</p></div></div>';
        if (!$history) {
            echo '<div class="tai-empty">' . esc_html__('Історія порожня.', 'thesis-ai-bridge') . '</div></section>';
            return;
        }
        echo '<div class="tai-table-wrap"><table><thead><tr><th>' . esc_html__('Дата', 'thesis-ai-bridge') . '</th><th>' . esc_html__('Запит', 'thesis-ai-bridge') . '</th><th>' . esc_html__('Статус', 'thesis-ai-bridge') . '</th><th>' . esc_html__('Сторінки', 'thesis-ai-bridge') . '</th><th>' . esc_html__('Плагіни', 'thesis-ai-bridge') . '</th><th>' . esc_html__('Тривалість', 'thesis-ai-bridge') . '</th></tr></thead><tbody>';
        foreach (array_slice($history, 0, 8) as $item) {
            if (!is_array($item)) { continue; }
            $prompt = trim((string)($item['prompt'] ?? ''));
            $prompt = $prompt !== '' ? self::truncate($prompt, 72) : __('Build', 'thesis-ai-bridge');
            $status = (string)($item['status'] ?? 'unknown');
            echo '<tr><td>' . esc_html(self::format_datetime((string)($item['started_at'] ?? $item['requested_at'] ?? ''))) . '</td><td>' . esc_html($prompt) . '</td><td><span class="tai-table-status ' . esc_attr($status) . '">' . esc_html($status) . '</span></td><td>' . esc_html((string)count((array)($item['pages'] ?? []))) . '</td><td>' . esc_html((string)count((array)($item['plugins'] ?? []))) . '</td><td>' . esc_html(self::format_duration((int)($item['duration_seconds'] ?? 0))) . '</td></tr>';
        }
        echo '</tbody></table></div></section>';
    }

    private static function render_advanced(array $settings, array $status): void {
        echo '<details class="tai-card tai-advanced"><summary><span class="dashicons dashicons-admin-tools"></span>' . esc_html__('Розширені налаштування та діагностика', 'thesis-ai-bridge') . '</summary><div class="tai-advanced-body">';
        echo '<form method="post" action="options.php">';
        settings_fields('thesis_ai_bridge_settings_group');
        echo '<table class="form-table" role="presentation">';
        self::checkbox_row('external_api_enabled', __('Зовнішній Bridge API', 'thesis-ai-bridge'), __('У pull-режимі зазвичай не потрібен.', 'thesis-ai-bridge'), $settings);
        self::checkbox_row('existing_page_updates_enabled', __('Зміна існуючих сторінок', 'thesis-ai-bridge'), __('AI-generated drafts можна оновлювати без цього дозволу.', 'thesis-ai-bridge'), $settings);
        self::checkbox_row('site_settings_enabled', __('Налаштування сайту', 'thesis-ai-bridge'), __('Головна сторінка, меню та site identity.', 'thesis-ai-bridge'), $settings);
        self::checkbox_row('plugin_management_enabled', __('Approved plugins', 'thesis-ai-bridge'), __('Встановлення лише з вбудованого allowlist.', 'thesis-ai-bridge'), $settings);
        echo '</table>';
        submit_button(__('Зберегти дозволи', 'thesis-ai-bridge'));
        echo '</form><div class="tai-diagnostic-grid">';
        self::diagnostic('Bridge', (string)($status['bridge_version'] ?? THESIS_AI_BRIDGE_VERSION));
        self::diagnostic('WordPress', (string)($status['wordpress_version'] ?? get_bloginfo('version')));
        self::diagnostic('PHP', (string)($status['php_version'] ?? PHP_VERSION));
        self::diagnostic('HTTPS', !empty($status['https']) ? 'Yes' : 'No');
        self::diagnostic('Abilities API', !empty($status['native_abilities_api']) ? 'Native' : 'Fallback bridge');
        self::diagnostic('Execution', 'wordpress_pull');
        echo '</div></div></details>';
    }

    private static function planned_pages(array $active, array $last): array {
        $pages = [];
        foreach ((array)($active['bundle']['application_spec']['pages'] ?? []) as $page) {
            if (is_array($page)) { $pages[] = (string)($page['name'] ?? $page['title'] ?? $page['slug'] ?? ''); }
        }
        $pages = array_values(array_filter(array_unique($pages)));
        if ($pages) {
            return $pages;
        }
        // While a new build is still being planned, never show stale pages from
        // the previous run. That made a 3-page request look like the old 4/7-page
        // plan until planning finished.
        if (!empty($active)) {
            return [];
        }
        foreach ((array)($last['pages'] ?? []) as $page) {
            if (is_array($page)) { $pages[] = (string)($page['title'] ?? $page['slug'] ?? ''); }
        }
        return array_values(array_filter(array_unique($pages)));
    }

    private static function step_index(string $stage): int {
        $stage = sanitize_key($stage);
        if (in_array($stage, ['completed', 'quality', 'verification'], true)) { return 4; }
        if (in_array($stage, ['local_execution', 'repair', 'repairing', 'executing'], true)) { return 3; }
        if (in_array($stage, ['media_generation', 'media'], true)) { return 2; }
        if (in_array($stage, ['implementation_plan', 'plan_ready', 'ready'], true)) { return 2; }
        if (in_array($stage, ['design'], true)) { return 1; }
        return 0;
    }

    private static function stage_label(string $stage): string {
        $map = [
            'queued' => __('Запит у черзі', 'thesis-ai-bridge'),
            'starting' => __('Запускаємо агентів', 'thesis-ai-bridge'),
            'orchestrator' => __('Аналіз запиту', 'thesis-ai-bridge'),
            'architecture' => __('Архітектура та capabilities', 'thesis-ai-bridge'),
            'design' => __('Структура, контент і SEO', 'thesis-ai-bridge'),
            'implementation_plan' => __('План WordPress-дій', 'thesis-ai-bridge'),
            'plan_ready' => __('План готовий', 'thesis-ai-bridge'),
            'media_generation' => __('Генеруємо зображення', 'thesis-ai-bridge'),
            'media' => __('Генеруємо зображення', 'thesis-ai-bridge'),
            'local_execution' => __('Створюємо сайт у WordPress', 'thesis-ai-bridge'),
            'verification' => __('Перевіряємо результат', 'thesis-ai-bridge'),
            'quality' => __('QA та безпека', 'thesis-ai-bridge'),
            'repair' => __('Автоматичне виправлення', 'thesis-ai-bridge'),
            'edit_interpret' => __('Розбираємо правку', 'thesis-ai-bridge'),
            'edit_apply' => __('Застосовуємо правку', 'thesis-ai-bridge'),
            'edit_visual_check' => __('Перевіряємо рендер', 'thesis-ai-bridge'),
            'completed' => __('Готово', 'thesis-ai-bridge'),
            'idle' => __('Готово до запуску', 'thesis-ai-bridge'),
        ];
        return $map[sanitize_key($stage)] ?? ($stage !== '' ? $stage : __('Готово до запуску', 'thesis-ai-bridge'));
    }

    private static function agent_state(string $agent, string $stage): string {
        $step = self::step_index($stage);
        $index = ['orchestrator' => 0, 'architect' => 0, 'design' => 1, 'builder' => 3, 'quality' => 4][$agent] ?? 0;
        if (sanitize_key($stage) === 'idle') { return 'waiting'; }
        if ($step > $index) { return 'done'; }
        if ($step === $index) { return 'active'; }
        return 'waiting';
    }

    private static function require_admin(string $nonce_action): void {
        if (!current_user_can('manage_options')) {
            wp_die(esc_html__('Insufficient permissions.', 'thesis-ai-bridge'));
        }
        check_admin_referer($nonce_action);
    }

    private static function redirect_with_result(string $action, mixed $result): void {
        $args = ['page' => 'thesis-ai-builder'];
        if (is_wp_error($result)) {
            $args['thesis_ai_error'] = $result->get_error_message();
        } else {
            $messages = [
                'connect' => __('AI Builder підключено.', 'thesis-ai-bridge'),
                'disconnect' => __('AI Builder відключено.', 'thesis-ai-bridge'),
                'check' => __('З’єднання працює.', 'thesis-ai-bridge'),
                'build' => __('Build запущено. Стан зберігається у WordPress.', 'thesis-ai-bridge'),
                'demo' => __('Локальне демо завершено.', 'thesis-ai-bridge'),
                'publish' => __('AI-generated сторінки опубліковано після підтвердження.', 'thesis-ai-bridge'),
                'edit' => __('Правку прийнято. AI змінює сайт — прогрес видно нижче.', 'thesis-ai-bridge'),
                'undo_edit' => is_array($result) && !empty($result['message']) ? (string)$result['message'] : __('Правку скасовано.', 'thesis-ai-bridge'),
            ];
            $args['thesis_ai_message'] = $messages[$action] ?? __('Готово.', 'thesis-ai-bridge');
        }
        wp_safe_redirect(add_query_arg($args, admin_url('admin.php')));
        exit;
    }

    private static function checkbox_row(string $key, string $label, string $description, array $settings): void {
        $name = self::OPTION_SETTINGS . '[' . $key . ']';
        echo '<tr><th scope="row">' . esc_html($label) . '</th><td><label><input type="checkbox" name="' . esc_attr($name) . '" value="1" ' . checked(!empty($settings[$key]), true, false) . '> ' . esc_html($description) . '</label></td></tr>';
    }

    private static function diagnostic(string $label, string $value): void {
        echo '<div><small>' . esc_html($label) . '</small><strong>' . esc_html($value) . '</strong></div>';
    }

    private static function short_id(string $id): string {
        if ($id === '' || $id === '—') { return '—'; }
        return strlen($id) > 16 ? substr($id, 0, 8) . '…' . substr($id, -5) : $id;
    }

    private static function format_time(string $iso): string {
        $ts = $iso !== '' ? strtotime($iso) : false;
        return $ts ? wp_date('H:i:s', $ts) : '—';
    }

    private static function format_datetime(string $iso): string {
        $ts = $iso !== '' ? strtotime($iso) : false;
        return $ts ? wp_date('d.m.Y H:i', $ts) : '—';
    }

    private static function format_duration(int $seconds): string {
        if ($seconds <= 0) { return '—'; }
        $minutes = intdiv($seconds, 60);
        $seconds = $seconds % 60;
        return $minutes > 0 ? sprintf('%d хв %02d с', $minutes, $seconds) : sprintf('%d с', $seconds);
    }

    private static function truncate(string $value, int $length): string {
        if (function_exists('mb_strlen') && mb_strlen($value) > $length) {
            return mb_substr($value, 0, $length - 1) . '…';
        }
        return strlen($value) > $length ? substr($value, 0, $length - 1) . '…' : $value;
    }

    private static function text_length(string $value): int {
        return function_exists('mb_strlen') ? (int)mb_strlen($value) : strlen($value);
    }
}
