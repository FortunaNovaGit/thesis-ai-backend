<?php
/**
 * v0.18.1 storefront and leads.
 *
 * 1. Shop design: WooCommerce owns /shop/ (a product archive that Elementor Free
 *    cannot design, and that we never overwrite). The AI's Shop design lives in
 *    two editable Elementor templates shown above and below the product archive.
 *    An empty catalogue shows a designed, truthful "catalogue coming" block.
 * 2. Leads: every submission of the AI contact form is saved as a private
 *    "Заявка" in WordPress before mail is sent, so a host that cannot send
 *    e-mail never loses a customer's message.
 */
if (!defined('ABSPATH')) {
    exit;
}

final class Thesis_AI_Storefront {
    public const META_PART = '_thesis_ai_shop_part';
    public const LEAD_TYPE = 'tai_lead';
    public const FORM_TITLE = 'AI Contact';
    private static bool $lead_saved = false;

    public static function init(): void {
        add_action('woocommerce_before_main_content', [self::class, 'render_top'], 25);
        add_action('woocommerce_after_main_content', [self::class, 'render_bottom'], 5);
        add_filter('woocommerce_show_page_title', [self::class, 'show_page_title']);
        add_action('woocommerce_no_products_found', [self::class, 'render_empty_catalogue'], 6);
        add_filter('body_class', [self::class, 'body_class']);

        add_action('init', [self::class, 'register_leads']);
        add_action('wpcf7_before_send_mail', [self::class, 'save_lead'], 5, 3);
        add_action('wpcf7_mail_failed', [self::class, 'mark_mail_failed']);
        add_filter('wpcf7_feedback_response', [self::class, 'feedback_response'], 10, 2);
    }

    // ------------------------------------------------------------ shop design

    public static function part_post(string $part): ?WP_Post {
        $posts = get_posts([
            'post_type' => 'elementor_library', 'numberposts' => 1,
            'post_status' => ['publish', 'draft', 'pending', 'private'],
            'meta_key' => self::META_PART, 'meta_value' => $part,
        ]);
        return $posts && $posts[0] instanceof WP_Post ? $posts[0] : null;
    }

    /** Published parts for visitors; drafts only as a preview for editors. */
    private static function visible_part(string $part): ?WP_Post {
        if (!function_exists('is_shop') || !is_shop() || is_paged()) {
            return null;
        }
        $post = self::part_post($part);
        if (!$post) {
            return null;
        }
        if ($post->post_status === 'publish' || current_user_can('edit_pages')) {
            return $post;
        }
        return null;
    }

    private static function render_part(string $part): void {
        $post = self::visible_part($part);
        if (!$post || !class_exists('\\Elementor\\Plugin')) {
            return;
        }
        $html = \Elementor\Plugin::$instance->frontend->get_builder_content_for_display((int)$post->ID, true);
        if ($html === '') {
            return;
        }
        echo '<div class="tai-shop-part tai-shop-' . esc_attr($part) . '">';
        if ($post->post_status !== 'publish') {
            echo '<p class="tai-shop-preview-note">' . esc_html__('Попередній перегляд для редактора: відвідувачі побачать цей блок після публікації сайту.', 'thesis-ai-bridge') . '</p>';
        }
        echo $html; // phpcs:ignore WordPress.Security.EscapeOutput -- Elementor-rendered, sanitized on save.
        echo '</div>';
    }

    public static function render_top(): void {
        self::render_part('shop-top');
    }

    public static function render_bottom(): void {
        self::render_part('shop-bottom');
    }

    /** The designed intro already carries the H1; avoid a second plain title. */
    public static function show_page_title(bool $show): bool {
        return self::visible_part('shop-top') ? false : $show;
    }

    public static function body_class(array $classes): array {
        if (self::visible_part('shop-top') || self::visible_part('shop-bottom')) {
            $classes[] = 'thesis-ai-generated';
            $classes[] = 'thesis-ai-shop';
        }
        return $classes;
    }

    /** Visitors on an empty catalogue get a designed, honest message instead of a bare notice. */
    public static function render_empty_catalogue(): void {
        if (!function_exists('is_shop') || !is_shop() || current_user_can('edit_products')) {
            return; // editors see the draft-products preview from Thesis_AI_Bridge instead
        }
        remove_action('woocommerce_no_products_found', 'wc_no_products_found');
        $contact = get_page_by_path('contact');
        $link = ($contact instanceof WP_Post && $contact->post_status === 'publish') ? get_permalink($contact) : '';
        echo '<section class="tai-empty-catalogue"><span>' . esc_html__('Каталог', 'thesis-ai-bridge') . '</span>';
        echo '<h2>' . esc_html__('Каталог скоро з’явиться', 'thesis-ai-bridge') . '</h2>';
        echo '<p>' . esc_html__('Ми саме додаємо товари. Напишіть нам — підкажемо, що доступно зараз.', 'thesis-ai-bridge') . '</p>';
        if ($link) {
            echo '<a class="tai-empty-catalogue-cta" href="' . esc_url($link) . '">' . esc_html__('Написати нам', 'thesis-ai-bridge') . ' →</a>';
        }
        echo '</section>';
    }

    /** Publish the Shop templates together with the AI pages. */
    public static function publish_parts(): int {
        $count = 0;
        foreach (['shop-top', 'shop-bottom'] as $part) {
            $post = self::part_post($part);
            if ($post && in_array($post->post_status, ['draft', 'pending'], true)
                && (string)get_post_meta((int)$post->ID, '_thesis_ai_generated', true) === '1') {
                if (!is_wp_error(wp_update_post(['ID' => (int)$post->ID, 'post_status' => 'publish'], true))) {
                    $count++;
                }
            }
        }
        return $count;
    }

    // ------------------------------------------------------------------ leads

    public static function register_leads(): void {
        register_post_type(self::LEAD_TYPE, [
            'labels' => [
                'name' => __('Заявки з сайту', 'thesis-ai-bridge'),
                'singular_name' => __('Заявка', 'thesis-ai-bridge'),
                'menu_name' => __('Заявки', 'thesis-ai-bridge'),
            ],
            'public' => false, 'publicly_queryable' => false, 'exclude_from_search' => true,
            'show_ui' => true, 'show_in_menu' => 'thesis-ai-builder', 'show_in_rest' => false,
            'supports' => ['title', 'editor'], 'map_meta_cap' => true,
            'capability_type' => 'post',
            'capabilities' => ['create_posts' => 'do_not_allow'],
        ]);
    }

    private static function is_ai_form($contact_form): bool {
        return is_object($contact_form) && method_exists($contact_form, 'title') && $contact_form->title() === self::FORM_TITLE;
    }

    /** Save before mail is attempted: a failing mail server never loses the message. */
    public static function save_lead($contact_form, &$abort = false, $submission = null): void {
        if (!self::is_ai_form($contact_form)) {
            return;
        }
        if (!$submission && class_exists('WPCF7_Submission')) {
            $submission = WPCF7_Submission::get_instance();
        }
        if (!$submission || !method_exists($submission, 'get_posted_data')) {
            return;
        }
        $data = (array)$submission->get_posted_data();
        $name = sanitize_text_field((string)($data['your-name'] ?? ''));
        $email = sanitize_email((string)($data['your-email'] ?? ''));
        $phone = sanitize_text_field((string)($data['your-phone'] ?? ''));
        $message = sanitize_textarea_field((string)($data['your-message'] ?? ''));
        $lines = [
            __('Ім’я', 'thesis-ai-bridge') . ': ' . $name,
            'Email: ' . $email,
            __('Телефон', 'thesis-ai-bridge') . ': ' . $phone,
            '',
            $message,
        ];
        $id = wp_insert_post([
            'post_type' => self::LEAD_TYPE, 'post_status' => 'private',
            'post_title' => trim(($name !== '' ? $name : __('Заявка', 'thesis-ai-bridge')) . ' — ' . wp_date('d.m.Y H:i')),
            'post_content' => implode("\n", $lines),
        ], true);
        if (!is_wp_error($id) && $id) {
            update_post_meta((int)$id, '_tai_lead_email', $email);
            self::$lead_saved = true;
            $GLOBALS['thesis_ai_last_lead_id'] = (int)$id;
        }
    }

    public static function mark_mail_failed($contact_form): void {
        if (self::is_ai_form($contact_form) && !empty($GLOBALS['thesis_ai_last_lead_id'])) {
            update_post_meta((int)$GLOBALS['thesis_ai_last_lead_id'], '_tai_mail_failed', '1');
            update_option('thesis_ai_lead_mail_failed', gmdate('c'), false);
        }
    }

    /**
     * When the host cannot send e-mail but the lead is safely stored, the
     * visitor sees a success message instead of a scary error.
     */
    public static function feedback_response($response, $result) {
        if (self::$lead_saved && is_array($response) && ($response['status'] ?? '') === 'mail_failed') {
            $response['status'] = 'mail_sent';
            $response['message'] = __('Дякуємо! Заявку отримано — ми зв’яжемося з вами.', 'thesis-ai-bridge');
        }
        return $response;
    }

    /** For the admin dashboard: how many leads, and whether mail failed recently. */
    public static function lead_stats(): array {
        $counts = wp_count_posts(self::LEAD_TYPE);
        return [
            'total' => (int)($counts->private ?? 0),
            'mail_failed_at' => (string)get_option('thesis_ai_lead_mail_failed', ''),
            'list_url' => admin_url('edit.php?post_type=' . self::LEAD_TYPE),
        ];
    }
}
