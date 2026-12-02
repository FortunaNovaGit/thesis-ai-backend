<?php
/**
 * v0.14 Site chrome: a designed header and footer for AI-built pages.
 *
 * Elementor Free has no Theme Builder, so the chrome is rendered by the
 * Bridge from a small, sanitized settings array (never LLM HTML/CSS):
 *  - brand / tagline / CTA come from the validated build plan;
 *  - navigation is the normal WordPress menu (editable in Appearance → Menus);
 *  - every text and style is editable in Thesis AI → "Шапка і підвал".
 * Works with Hello Elementor (its header/footer are switched off through the
 * theme's own `hello_elementor_header_footer` filter). With other themes it
 * does nothing and the theme header stays untouched.
 */

declare(strict_types=1);

if (!defined('ABSPATH')) {
    exit;
}

final class Thesis_AI_Site_Chrome {
    public const OPTION = 'thesis_ai_bridge_site_chrome';
    public const HEADER_STYLES = ['solid', 'overlay', 'centered', 'pill'];
    public const FOOTER_STYLES = ['editorial', 'dark', 'minimal'];
    private static ?bool $applies = null;

    public static function init(): void {
        add_filter('hello_elementor_header_footer', [self::class, 'filter_theme_chrome'], 20);
        add_action('wp_body_open', [self::class, 'print_header'], 5);
        add_action('wp_footer', [self::class, 'print_footer'], 1);
        add_action('wp_enqueue_scripts', [self::class, 'enqueue'], 20);
        add_filter('body_class', [self::class, 'body_class']);
        add_action('admin_post_thesis_ai_chrome', [self::class, 'save_from_admin']);
    }

    /** Pure normalisation of untrusted input (backend plan or admin form). */
    public static function sanitize(array $input, array $previous = []): array {
        $text = static function ($value, int $max): string {
            $value = trim(sanitize_text_field((string)$value));
            return function_exists('mb_substr') ? mb_substr($value, 0, $max) : substr($value, 0, $max);
        };
        $url = (string)($input['cta_url'] ?? '');
        // Same rule as the backend: internal paths or in-page anchors only.
        if (!preg_match('~^(/(?!/)[^\s<>"\\\\]{0,200}|#[A-Za-z][\w-]{0,79})$~', $url)) {
            $url = '';
        }
        $header = (string)($input['header_style'] ?? '');
        $footer = (string)($input['footer_style'] ?? '');
        return [
            'enabled' => array_key_exists('enabled', $input) ? !empty($input['enabled']) : (bool)($previous['enabled'] ?? true),
            'site_wide' => !empty($input['site_wide']),
            'brand' => $text($input['brand'] ?? '', 60),
            'tagline' => $text($input['tagline'] ?? '', 160),
            'cta_label' => $url !== '' ? $text($input['cta_label'] ?? '', 40) : '',
            'cta_url' => $url,
            'header_style' => in_array($header, self::HEADER_STYLES, true) ? $header : 'solid',
            'footer_style' => in_array($footer, self::FOOTER_STYLES, true) ? $footer : 'editorial',
            'updated_at' => gmdate('c'),
        ];
    }

    public static function settings(): array {
        $value = get_option(self::OPTION, []);
        return is_array($value) ? $value : [];
    }

    /** Called by apply-site-design; returns what was stored. */
    public static function store(array $input): array {
        $chrome = self::sanitize($input, self::settings());
        // A re-build must not silently re-enable chrome the owner switched off,
        // nor drop the owner's choice to show it site-wide.
        $previous = self::settings();
        if (isset($previous['enabled']) && !$previous['enabled']) { $chrome['enabled'] = false; }
        if (!empty($previous['site_wide'])) { $chrome['site_wide'] = true; }
        update_option(self::OPTION, $chrome, false);
        self::$applies = null;
        return $chrome;
    }

    private static function theme_supported(): bool {
        return function_exists('get_template') && get_template() === 'hello-elementor';
    }

    private static function in_scope(array $chrome): bool {
        if (!empty($chrome['site_wide'])) { return true; }
        if (function_exists('is_woocommerce') && (is_woocommerce() || is_cart() || is_checkout() || is_account_page())) {
            return true;
        }
        if (is_front_page() || is_singular('page')) {
            $id = get_queried_object_id();
            return $id && get_post_meta($id, '_thesis_ai_generated', true) === '1';
        }
        return false;
    }

    public static function applies(): bool {
        if (self::$applies !== null) { return self::$applies; }
        if (is_admin() || !self::theme_supported()) { return self::$applies = false; }
        $chrome = self::settings();
        if (empty($chrome['enabled']) || ($chrome['brand'] ?? '') === '') { return self::$applies = false; }
        return self::$applies = self::in_scope($chrome);
    }

    public static function filter_theme_chrome($show) {
        return self::applies() ? false : $show;
    }

    public static function body_class(array $classes): array {
        if (self::applies()) {
            $chrome = self::settings();
            $classes[] = 'tai-has-chrome';
            $classes[] = 'tai-chrome-h-' . sanitize_html_class((string)$chrome['header_style']);
        }
        return $classes;
    }

    public static function enqueue(): void {
        if (!self::applies()) { return; }
        wp_enqueue_style('thesis-ai-site-chrome', plugins_url('assets/site-chrome.css', THESIS_AI_BRIDGE_FILE), [], THESIS_AI_BRIDGE_VERSION);
        // Header/footer also appear on WooCommerce pages, where Elementor does
        // not load the page fonts. Only the two design-system families.
        $design = get_option('thesis_ai_bridge_site_design', []);
        $families = [];
        foreach (['heading_font', 'body_font'] as $key) {
            $family = trim(preg_replace('/[^A-Za-z0-9 ]/', '', (string)($design[$key] ?? '')));
            if ($family !== '' && !in_array($family, $families, true)) { $families[] = $family; }
        }
        if ($families) {
            $query = implode('&', array_map(static fn($f) => 'family=' . rawurlencode($f) . ':wght@400;500;600;700', $families));
            wp_enqueue_style('thesis-ai-chrome-fonts', 'https://fonts.googleapis.com/css2?' . $query . '&display=swap', [], null);
        }
    }

    /** Menu items from the menu assigned to the theme header location. */
    public static function nav_items(): array {
        $locations = get_theme_mod('nav_menu_locations', []);
        $menu_id = 0;
        foreach (['menu-1', 'primary', 'main-menu', 'header'] as $location) {
            if (!empty($locations[$location])) { $menu_id = (int)$locations[$location]; break; }
        }
        if (!$menu_id) {
            $menu = wp_get_nav_menu_object('AI Primary');
            $menu_id = $menu ? (int)$menu->term_id : 0;
        }
        $items = [];
        $current = get_queried_object_id();
        foreach ($menu_id ? (wp_get_nav_menu_items($menu_id) ?: []) : [] as $item) {
            if ((int)$item->menu_item_parent !== 0) { continue; }
            $items[] = ['label' => (string)$item->title, 'url' => (string)$item->url,
                        'current' => $current && (int)$item->object_id === (int)$current];
            if (count($items) >= 7) { break; }
        }
        return $items;
    }

    private static function cta_href(string $url, string $home): string {
        if ($url === '') { return ''; }
        // In-page anchors belong to the home page; elsewhere point back to it.
        return $url[0] === '#' ? rtrim($home, '/') . '/' . $url : rtrim($home, '/') . $url;
    }

    private static function nav_list(array $items, string $class): string {
        $out = '<ul class="' . esc_attr($class) . '">';
        foreach ($items as $item) {
            $current = !empty($item['current']) ? ' aria-current="page"' : '';
            $out .= '<li><a href="' . esc_url((string)$item['url']) . '"' . $current . '>' . esc_html((string)$item['label']) . '</a></li>';
        }
        return $out . '</ul>';
    }

    /** Pure renderer: markup depends only on its arguments (unit-testable). */
    public static function render_header(array $chrome, array $nav, string $home, string $logo_html = ''): string {
        $brand = (string)($chrome['brand'] ?? '');
        $style = in_array($chrome['header_style'] ?? '', self::HEADER_STYLES, true) ? $chrome['header_style'] : 'solid';
        $brand_html = $logo_html !== '' ? $logo_html : '<span class="tai-h-wordmark">' . esc_html($brand) . '</span>';
        $cta = '';
        $href = self::cta_href((string)($chrome['cta_url'] ?? ''), $home);
        if ($href !== '' && ($chrome['cta_label'] ?? '') !== '') {
            $cta = '<a class="tai-h-cta" href="' . esc_url($href) . '"><span>' . esc_html((string)$chrome['cta_label']) . '</span><span class="tai-h-arrow" aria-hidden="true">→</span></a>';
        }
        $nav_html = $nav ? '<nav class="tai-h-nav" aria-label="Головне меню">' . self::nav_list($nav, 'tai-h-menu') . '</nav>' : '';
        $mobile = ($nav || $cta) ? '<details class="tai-h-mobile"><summary aria-label="Відкрити меню"><span class="tai-h-burger" aria-hidden="true"></span></summary>'
            . '<div class="tai-h-sheet">' . self::nav_list($nav, 'tai-h-sheet-menu') . $cta . '</div></details>' : '';
        return '<header class="tai-chrome-header tai-h-' . esc_attr($style) . '" id="tai-top">'
            . '<div class="tai-h-inner">'
            . '<a class="tai-h-brand" href="' . esc_url($home) . '" rel="home">' . $brand_html . '</a>'
            . $nav_html . ($cta !== '' ? '<div class="tai-h-actions">' . $cta . '</div>' : '') . $mobile
            . '</div></header>';
    }

    public static function render_footer(array $chrome, array $nav, string $home, int $year): string {
        $brand = (string)($chrome['brand'] ?? '');
        $style = in_array($chrome['footer_style'] ?? '', self::FOOTER_STYLES, true) ? $chrome['footer_style'] : 'editorial';
        $tagline = (string)($chrome['tagline'] ?? '');
        $href = self::cta_href((string)($chrome['cta_url'] ?? ''), $home);
        $cta = ($href !== '' && ($chrome['cta_label'] ?? '') !== '')
            ? '<a class="tai-f-cta" href="' . esc_url($href) . '">' . esc_html((string)$chrome['cta_label']) . ' <span aria-hidden="true">→</span></a>' : '';
        $columns = '<div class="tai-f-brandcol"><a class="tai-f-wordmark" href="' . esc_url($home) . '">' . esc_html($brand) . '</a>'
            . ($tagline !== '' ? '<p class="tai-f-note">' . esc_html($tagline) . '</p>' : '') . '</div>';
        if ($nav) {
            $columns .= '<nav class="tai-f-nav" aria-label="Меню в підвалі"><p class="tai-f-label">Навігація</p>' . self::nav_list($nav, 'tai-f-menu') . '</nav>';
        }
        if ($cta !== '') {
            $columns .= '<div class="tai-f-action"><p class="tai-f-label">Наступний крок</p>' . $cta . '</div>';
        }
        $giant = $style === 'minimal' ? '' : '<p class="tai-f-giant" aria-hidden="true">' . esc_html($brand) . '</p>';
        return '<footer class="tai-chrome-footer tai-f-' . esc_attr($style) . '">'
            . '<div class="tai-f-inner"><div class="tai-f-top">' . $columns . '</div>' . $giant
            . '<div class="tai-f-bottom"><span>© ' . esc_html((string)$year) . ' ' . esc_html($brand) . '</span>'
            . '<a class="tai-f-up" href="#tai-top">Нагору <span aria-hidden="true">↑</span></a></div>'
            . '</div></footer>';
    }

    public static function print_header(): void {
        if (!self::applies()) { return; }
        $logo = function_exists('has_custom_logo') && has_custom_logo() ? (string)get_custom_logo() : '';
        // get_custom_logo() wraps the image in its own link; keep only the <img>.
        if ($logo !== '' && preg_match('~<img[^>]+>~', $logo, $match)) { $logo = $match[0]; } else { $logo = ''; }
        echo self::render_header(self::settings(), self::nav_items(), home_url('/'), $logo); // phpcs:ignore -- escaped in renderer
    }

    public static function print_footer(): void {
        if (!self::applies()) { return; }
        echo self::render_footer(self::settings(), self::nav_items(), home_url('/'), (int)gmdate('Y')); // phpcs:ignore -- escaped in renderer
    }

    public static function save_from_admin(): void {
        if (!current_user_can('manage_options')) { wp_die('Forbidden', 403); }
        check_admin_referer('thesis_ai_chrome');
        $input = wp_unslash($_POST);
        $chrome = self::sanitize([
            'enabled' => !empty($input['chrome_enabled']),
            'site_wide' => !empty($input['chrome_site_wide']),
            'brand' => $input['chrome_brand'] ?? '',
            'tagline' => $input['chrome_tagline'] ?? '',
            'cta_label' => $input['chrome_cta_label'] ?? '',
            'cta_url' => $input['chrome_cta_url'] ?? '',
            'header_style' => $input['chrome_header_style'] ?? '',
            'footer_style' => $input['chrome_footer_style'] ?? '',
        ]);
        update_option(self::OPTION, $chrome, false);
        wp_safe_redirect(add_query_arg(['page' => 'thesis-ai-bridge', 'thesis_ai_chrome' => 'saved'], admin_url('admin.php')) . '#tai-chrome');
        exit;
    }

    public static function render_admin_card(): void {
        $c = self::settings();
        $header_labels = ['solid' => 'Класична (лого · меню · кнопка)', 'overlay' => 'Прозора над першим екраном', 'centered' => 'Журнальна (лого по центру)', 'pill' => 'Плаваюча капсула'];
        $footer_labels = ['editorial' => 'Редакційний (великий напис бренду)', 'dark' => 'Темний', 'minimal' => 'Мінімальний'];
        $supported = self::theme_supported();
        ?>
        <section class="tai-card tai-chrome-card" id="tai-chrome">
            <div class="tai-card-head compact"><div><h2><span class="dashicons dashicons-align-center"></span>Шапка і підвал</h2>
            <p>AI створює їх під дизайн сайту. Пункти меню редагуються в «Зовнішній вигляд → Меню».</p></div></div>
            <?php if (!$supported) : ?>
                <p class="tai-chrome-note">Працює з темою Hello Elementor. З поточною темою лишається її власна шапка.</p>
            <?php endif; ?>
            <?php if (isset($_GET['thesis_ai_chrome'])) : ?><p class="tai-chrome-note"><strong>Збережено.</strong></p><?php endif; ?>
            <form method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>" class="tai-brief-grid">
                <input type="hidden" name="action" value="thesis_ai_chrome">
                <?php wp_nonce_field('thesis_ai_chrome'); ?>
                <label><span>Назва бренду</span><input type="text" name="chrome_brand" maxlength="60" value="<?php echo esc_attr((string)($c['brand'] ?? '')); ?>"></label>
                <label><span>Короткий опис у підвалі</span><input type="text" name="chrome_tagline" maxlength="160" value="<?php echo esc_attr((string)($c['tagline'] ?? '')); ?>"></label>
                <label><span>Текст кнопки</span><input type="text" name="chrome_cta_label" maxlength="40" value="<?php echo esc_attr((string)($c['cta_label'] ?? '')); ?>"></label>
                <label><span>Посилання кнопки</span><input type="text" name="chrome_cta_url" maxlength="200" placeholder="/shop/ або #faq" value="<?php echo esc_attr((string)($c['cta_url'] ?? '')); ?>"><small>Лише сторінки цього сайту (/…) або якір (#…).</small></label>
                <label><span>Стиль шапки</span><select name="chrome_header_style"><?php foreach ($header_labels as $value => $label) : ?><option value="<?php echo esc_attr($value); ?>" <?php selected((string)($c['header_style'] ?? 'solid'), $value); ?>><?php echo esc_html($label); ?></option><?php endforeach; ?></select></label>
                <label><span>Стиль підвалу</span><select name="chrome_footer_style"><?php foreach ($footer_labels as $value => $label) : ?><option value="<?php echo esc_attr($value); ?>" <?php selected((string)($c['footer_style'] ?? 'editorial'), $value); ?>><?php echo esc_html($label); ?></option><?php endforeach; ?></select></label>
                <label class="tai-brief-wide"><input type="checkbox" name="chrome_enabled" value="1" <?php checked(!empty($c['enabled']) || !isset($c['enabled'])); ?>> Показувати AI-шапку і підвал на AI-сторінках і сторінках магазину</label>
                <label class="tai-brief-wide"><input type="checkbox" name="chrome_site_wide" value="1" <?php checked(!empty($c['site_wide'])); ?>> Показувати на всьому сайті (включно зі старими сторінками й записами)</label>
                <p class="tai-brief-wide"><button type="submit" class="button button-primary">Зберегти шапку і підвал</button></p>
            </form>
        </section>
        <?php
    }
}
