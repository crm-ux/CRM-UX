# -*- coding: utf-8 -*-
from odoo import models, fields, api
import base64
import io
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.utils import formataddr, formatdate, make_msgid

_logger = logging.getLogger(__name__)

class AuthEmailTemplate(models.Model):
    _name = 'auth.email.template'
    _description = 'Authentication & Invitation Email Template'
    _order = 'sequence, id'

    name = fields.Char(string='Template Name', required=True, readonly=True)
    template_key = fields.Selection([
        ('employee_invitation', 'Employee Invitation & Activation'),
        ('reset_password', 'Password Reset Request'),
        ('password_changed', 'Password Successfully Changed / Account Activated')
    ], string='Template Type', required=True, readonly=True, index=True)
    sequence = fields.Integer(string='Sequence', default=10)

    # Email Details
    subject = fields.Char(string='Email Subject', required=True)
    
    # Header Branding & Logo
    company_name = fields.Char(string='Company Brand Name')
    custom_logo = fields.Binary(string='Company Logo / Header Image', attachment=True)
    display_logo = fields.Binary(string='Display Logo', compute='_compute_display_logo')

    def _get_custom_logo_data(self):
        """Return raw base64 custom_logo bytes/str, resolving _origin if Odoo passes human_size during onchange."""
        self.ensure_one()
        logo_data = self.with_context(bin_size=False).custom_logo
        if logo_data and ((isinstance(logo_data, bytes) and b' ' in logo_data) or (isinstance(logo_data, str) and ' ' in logo_data)):
            logo_data = self._origin.with_context(bin_size=False).custom_logo if self._origin else False
        return logo_data

    @api.depends('custom_logo')
    def _compute_display_logo(self):
        comp = self.env.company.with_context(bin_size=False) if self.env.company else False
        c_logo = comp.logo if comp and comp.logo else False
        for rec in self:
            rec.display_logo = rec._get_custom_logo_data() or c_logo

    @api.model
    def web_search_read(self, domain=None, specification=None, offset=0, limit=None, order=None, count_limit=None):
        # Auto-delete dummy test template permanently from Postgres table
        try:
            dummy = self.sudo().search([('name', 'ilike', 'Dummy Test Template')])
            if dummy:
                dummy.unlink()
        except Exception:
            pass
        return super().web_search_read(domain=domain, specification=specification, offset=offset, limit=limit, order=order, count_limit=count_limit)

    # Content Fields
    heading = fields.Char(string='Email Heading / Title', required=True)
    body_text = fields.Text(string='Email Message / Body Text', required=True)
    
    show_user_id = fields.Boolean(string='Display User ID / Login Key', default=True,
                                  help='If checked, displays the user login / key username in the email body.')
    user_id_label = fields.Char(string='User ID Label', default='User ID / Login')
    
    button_label = fields.Char(string='Button Text')
    button_color = fields.Char(string='Button Color', default='#1a3d6e')
    
    show_reject_button = fields.Boolean(string='Show Reject Button', default=True,
                                        help='If enabled on Employee Invitation, displays a Reject Invitation button inside the email.')
    reject_button_label = fields.Char(string='Reject Button Text', default='Reject Invitation')
    reject_button_color = fields.Char(string='Reject Button Color', default='#dc3545')
    
    footer_text = fields.Text(string='Footer Disclaimer / Contact Info')
    
    # Expiration Configuration (Client sets the limit manually in hours or days)
    link_expiry_value = fields.Integer(string='Link Expiry Limit', default=24,
                                       help='Number of hours or days before the link expires.')
    link_expiry_unit = fields.Selection([
        ('hours', 'Hours'),
        ('days', 'Days'),
    ], string='Expiry Unit', default='hours', required=True)
    
    send_confirmation = fields.Boolean(string='Send Confirmation / Alert Email', default=True,
                                       help='If enabled, sends a confirmation email to the user upon successful action.')

    # Live Preview HTML
    preview_html = fields.Html(string='Live Email Preview', compute='_compute_preview_html', sanitize=False)

    @api.depends('name', 'subject', 'company_name', 'heading', 'body_text', 'show_user_id', 'user_id_label',
                 'button_label', 'button_color', 'show_reject_button', 'reject_button_label',
                 'reject_button_color', 'footer_text', 'custom_logo')
    def _compute_preview_html(self):
        for rec in self:
            active_comp_name, logo_data = rec._resolve_branding()
            logo_bytes, img_subtype = rec._prepare_logo_image_bytes(logo_data)
            if logo_bytes:
                b64_str = base64.b64encode(logo_bytes).decode('ascii')
                logo_html = f'<img src="data:image/{img_subtype};base64,{b64_str}" style="max-height: 55px; max-width: 220px; object-fit: contain; display: inline-block;" alt="{active_comp_name}"/>'
            elif logo_data:
                # Fallback for non-raster logos (e.g. SVG) using persisted origin ID instead of NewId
                origin_id = rec._origin.id if rec._origin else rec.id
                if rec.custom_logo and isinstance(origin_id, int):
                    img_src = f"/web/image?model=auth.email.template&id={origin_id}&field=custom_logo"
                else:
                    comp = self.env.company
                    img_src = f"/web/image?model=res.company&id={comp.id}&field=logo" if comp else ''
                logo_html = f'<img src="{img_src}" style="max-height: 55px; max-width: 220px; object-fit: contain; display: inline-block;" alt="{active_comp_name}"/>' if img_src else f'<div style="width: 50px; height: 50px; background: {rec.button_color or "#1a3d6e"}; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; color: white; font-size: 24px; font-weight: bold; line-height: 50px; margin: 0 auto;">{active_comp_name[:1]}</div>'
            else:
                logo_html = f'<div style="width: 50px; height: 50px; background: {rec.button_color or "#1a3d6e"}; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; color: white; font-size: 24px; font-weight: bold; line-height: 50px; margin: 0 auto;">{active_comp_name[:1]}</div>'

            # User ID / Login row
            user_id_row = ''
            if rec.show_user_id:
                label = rec.user_id_label or 'User ID / Login'
                user_id_row = f'''
                <div style="background: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 8px; padding: 12px 18px; margin: 18px 0; text-align: left;">
                    <span style="color: #64748B; font-size: 12px; display: block; font-weight: 500; text-transform: uppercase; letter-spacing: 0.5px;">{label}</span>
                    <strong style="color: #0F172A; font-size: 15px; font-family: monospace;">[Employee User ID]</strong>
                </div>
                '''

            # Action Button(s)
            btn_html = rec._build_action_buttons_html(action_url='javascript:void(0)', reject_url='javascript:void(0)')

            # Body lines formatted
            raw_body = (rec.body_text or '').replace('\n', '<br/>')
            raw_footer = (rec.footer_text or '').replace('\n', '<br/>')

            html = f'''
            <div style="background-color: #F1F5F9; padding: 30px 15px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
                <div style="max-width: 540px; margin: 0 auto; background: #FFFFFF; border-radius: 10px; border: 1px solid #E2E8F0; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); overflow: hidden;">
                    
                    <!-- Header with Company Logo & Name -->
                    <div style="background: #FFFFFF; padding: 25px 30px 15px 30px; text-align: center; border-bottom: 2px solid #F1F5F9;">
                        {logo_html}
                        <h3 style="color: #1E293B; margin: 10px 0 0 0; font-size: 18px; font-weight: 700;">{active_comp_name}</h3>
                    </div>

                    <!-- Email Body Content -->
                    <div style="padding: 28px 32px;">
                        <h2 style="color: {rec.button_color or '#1a3d6e'}; font-size: 18px; margin: 0 0 16px 0; font-weight: 700;">
                            {rec.heading or ''}
                        </h2>

                        <p style="color: #334155; font-size: 14px; margin: 0 0 14px 0;">Hello <strong>[Employee Name]</strong>,</p>

                        <div style="color: #475569; font-size: 14px; line-height: 1.6; margin: 0 0 16px 0;">
                            {raw_body}
                        </div>

                        {user_id_row}

                        {btn_html}

                        <div style="color: #64748B; font-size: 12px; line-height: 1.5; margin-top: 20px; border-top: 1px solid #F1F5F9; padding-top: 14px;">
                            {raw_footer}
                        </div>
                    </div>

                    <!-- Footer Copyright -->
                    <div style="background: #F8FAFC; padding: 14px 20px; text-align: center; border-top: 1px solid #E2E8F0;">
                        <p style="color: #94A3B8; font-size: 11px; margin: 0;">
                            &copy; {active_comp_name}. All rights reserved.
                        </p>
                    </div>

                </div>
            </div>
            '''
            rec.preview_html = html

    def _resolve_branding(self, user=None):
        """Resolve brand name & raw base64 logo from template override or user's Default Company (user.company_id)."""
        self.ensure_one()
        rec_bin = self.with_context(bin_size=False)
        env_company = self.env.company
        user_company = user.company_id if user else False
        # Always use the target user's Default Company (User form) first; fall back to active company in live preview
        company = user_company or env_company

        comp_bin = company.with_context(bin_size=False) if company else False
        comp_name = rec_bin.company_name or (comp_bin.name if comp_bin else 'CRM')
        logo_data = self._get_custom_logo_data()
        if not logo_data:
            logo_data = (comp_bin and comp_bin.logo) or False
        return comp_name, logo_data

    def _prepare_logo_image_bytes(self, logo_data):
        """Decode base64 logo and normalize/resize to lightweight PNG/JPEG so Gmail never clips or rejects it."""
        if not logo_data:
            return None, 'png'
        try:
            raw_bytes = base64.b64decode(logo_data)
        except Exception:
            return None, 'png'

        # Normalize to PNG/JPEG and resize if oversized so email remains lightweight and universally rendered
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(raw_bytes))
            if img.mode in ('RGBA', 'LA', 'P'):
                img = img.convert('RGBA')
            else:
                img = img.convert('RGB')
            max_w, max_h = 440, 120
            if img.width > max_w or img.height > max_h:
                img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format='PNG', optimize=True)
            return buf.getvalue(), 'png'
        except Exception:
            # Fallback magic-byte check if PIL cannot decode (e.g. SVG)
            if raw_bytes.startswith(b'\x89PNG'):
                return raw_bytes, 'png'
            if raw_bytes.startswith(b'\xff\xd8'):
                return raw_bytes, 'jpeg'
            if raw_bytes.startswith(b'GIF8'):
                return raw_bytes, 'gif'
            return None, 'png'

    def _build_action_buttons_html(self, action_url='', reject_url=''):
        """Render the primary action button and optional Reject button for Employee Invitation."""
        self.ensure_one()
        buttons = []
        if self.button_label and action_url:
            btn_color = self.button_color or '#1a3d6e'
            buttons.append(
                f'<a href="{action_url}" style="background: {btn_color}; color: #FFFFFF !important; text-decoration: none; '
                f'padding: 13px 28px; border-radius: 6px; font-weight: 600; font-size: 14px; display: inline-block; '
                f'margin: 5px 6px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">{self.button_label}</a>'
            )
        if self.template_key == 'employee_invitation' and self.show_reject_button and reject_url:
            rej_label = self.reject_button_label or 'Reject Invitation'
            rej_color = self.reject_button_color or '#dc3545'
            buttons.append(
                f'<a href="{reject_url}" style="background: #FFFFFF; color: {rej_color} !important; border: 1.5px solid {rej_color}; '
                f'text-decoration: none; padding: 11.5px 24px; border-radius: 6px; font-weight: 600; font-size: 14px; '
                f'display: inline-block; margin: 5px 6px;">{rej_label}</a>'
            )
        if not buttons:
            return ''
        return f'<div style="text-align: center; margin: 26px 0;">{"".join(buttons)}</div>'

    def render_email_content(self, user, action_url='', use_cid=False, reject_url=''):
        """Renders dynamic email subject and HTML body for a specific user and company."""
        self.ensure_one()
        comp_name, logo_data = self._resolve_branding(user=user)

        if logo_data:
            if use_cid:
                logo_src = 'cid:company_logo'
            else:
                logo_b64 = logo_data.decode('utf-8') if isinstance(logo_data, bytes) else str(logo_data)
                logo_src = f"data:image/png;base64,{logo_b64}"
            logo_html = f'<img src="{logo_src}" style="max-height: 55px; max-width: 220px; object-fit: contain; display: inline-block;" alt="{comp_name}"/>'
        else:
            logo_html = f'<div style="width: 50px; height: 50px; background: {self.button_color or "#1a3d6e"}; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; color: white; font-size: 24px; font-weight: bold; line-height: 50px; margin: 0 auto;">{comp_name[:1]}</div>'

        # User Login Row
        user_id_row = ''
        if self.show_user_id:
            label = self.user_id_label or 'User ID / Login'
            login_val = user.login or user.email or ''
            user_id_row = f'''
            <div style="background: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 8px; padding: 12px 18px; margin: 18px 0; text-align: left;">
                <span style="color: #64748B; font-size: 12px; display: block; font-weight: 500; text-transform: uppercase; letter-spacing: 0.5px;">{label}</span>
                <strong style="color: #0F172A; font-size: 15px; font-family: monospace;">{login_val}</strong>
            </div>
            '''

        # Action Button(s)
        btn_html = self._build_action_buttons_html(action_url=action_url, reject_url=reject_url)

        raw_body = (self.body_text or '').replace('\n', '<br/>')
        raw_footer = (self.footer_text or '').replace('\n', '<br/>')
        user_name = user.name or user.login or 'User'

        body_html = f'''
        <div style="background-color: #F1F5F9; padding: 30px 15px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
            <div style="max-width: 540px; margin: 0 auto; background: #FFFFFF; border-radius: 10px; border: 1px solid #E2E8F0; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); overflow: hidden;">
                
                <div style="background: #FFFFFF; padding: 25px 30px 15px 30px; text-align: center; border-bottom: 2px solid #F1F5F9;">
                    {logo_html}
                    <h3 style="color: #1E293B; margin: 10px 0 0 0; font-size: 18px; font-weight: 700;">{comp_name}</h3>
                </div>

                <div style="padding: 28px 32px;">
                    <h2 style="color: {self.button_color or '#1a3d6e'}; font-size: 18px; margin: 0 0 16px 0; font-weight: 700;">
                        {self.heading or ''}
                    </h2>

                    <p style="color: #334155; font-size: 14px; margin: 0 0 14px 0;">Hello <strong>{user_name}</strong>,</p>

                    <div style="color: #475569; font-size: 14px; line-height: 1.6; margin: 0 0 16px 0;">
                        {raw_body}
                    </div>

                    {user_id_row}

                    {btn_html}

                    <div style="color: #64748B; font-size: 12px; line-height: 1.5; margin-top: 20px; border-top: 1px solid #F1F5F9; padding-top: 14px;">
                        {raw_footer}
                    </div>
                </div>

                <div style="background: #F8FAFC; padding: 14px 20px; text-align: center; border-top: 1px solid #E2E8F0;">
                    <p style="color: #94A3B8; font-size: 11px; margin: 0;">
                        &copy; {comp_name}. All rights reserved.
                    </p>
                </div>

            </div>
        </div>
        '''

        # Dynamic subject
        subject = self.subject or f"Notification from {comp_name}"
        return {
            'subject': subject,
            'body_html': body_html,
            'comp_name': comp_name,
            'logo_data': logo_data,
        }

    def _normalize_action_url(self, action_url):
        """Ensure email button URLs always include the active request host & port (e.g. :8070) so they never 404."""
        if not action_url:
            return ''
        url = str(action_url).strip()
        req_host_url = ''
        try:
            from odoo.http import request
            if request and hasattr(request, 'httprequest') and request.httprequest:
                req_host_url = (request.httprequest.host_url or '').rstrip('/')
        except Exception:
            req_host_url = ''

        cfg_base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url', '') or '').rstrip('/')
        base_url = req_host_url or cfg_base

        if url.startswith('http://') or url.startswith('https://'):
            if req_host_url:
                from urllib.parse import urlsplit, urlunsplit
                parts = urlsplit(url)
                req_parts = urlsplit(req_host_url)
                url = urlunsplit((req_parts.scheme, req_parts.netloc, parts.path, parts.query, parts.fragment))
        elif base_url:
            if not url.startswith('/'):
                url = '/' + url
            url = f"{base_url}{url}"

        if '34.14.132.247' in url and ':8070' not in url:
            url = url.replace('34.14.132.247', '34.14.132.247:8070')
        return url

    def send_templated_email(self, user, recipient_email, action_url='', mail_server=None, raise_exception=True, reject_url=''):
        """Send email via ir.mail_server with inline CID logo attachment so Gmail renders it cleanly without clipping."""
        self.ensure_one()
        action_url = self._normalize_action_url(action_url)
        reject_url = self._normalize_action_url(reject_url)
        rendered = self.render_email_content(user=user, action_url=action_url, use_cid=True, reject_url=reject_url)
        logo_bytes, img_subtype = self._prepare_logo_image_bytes(rendered.get('logo_data'))

        # If logo could not be converted to an inline image, replace cid tag with clean initial avatar
        body_html = rendered['body_html']
        comp_name = rendered['comp_name']
        if not logo_bytes and 'cid:company_logo' in body_html:
            import re
            avatar = f'<div style="width: 50px; height: 50px; background: {self.button_color or "#1a3d6e"}; border-radius: 50%; display: inline-block; color: white; font-size: 24px; font-weight: bold; line-height: 50px; text-align: center; margin: 0 auto;">{comp_name[:1]}</div>'
            body_html = re.sub(r'<img[^>]*cid:company_logo[^>]*>', avatar, body_html)

        if not mail_server:
            mail_server = self.env['ir.mail_server'].sudo().search([('active', '=', True)], limit=1)
        user_smtp = mail_server.smtp_user if mail_server and mail_server.smtp_user else 'crm@yantradynamics.in'
        email_from = formataddr((comp_name, user_smtp))

        msg = MIMEMultipart('related')
        msg['Subject'] = rendered['subject']
        msg['From'] = email_from
        msg['To'] = recipient_email
        msg['Reply-To'] = email_from
        msg['Date'] = formatdate(localtime=True)
        msg['Message-ID'] = make_msgid()

        alt_part = MIMEMultipart('alternative')
        alt_part.attach(MIMEText(body_html, 'html', 'utf-8'))
        msg.attach(alt_part)

        if logo_bytes:
            img_part = MIMEImage(logo_bytes, _subtype=img_subtype)
            img_part.add_header('Content-ID', '<company_logo>')
            img_part.add_header('Content-Disposition', 'inline', filename=f'logo.{img_subtype}')
            msg.attach(img_part)

        try:
            self.env['ir.mail_server'].sudo().send_email(
                msg,
                mail_server_id=mail_server.id if mail_server else False,
            )
        except Exception as err:
            _logger.warning("Failed sending templated email (%s) to %s: %s", self.template_key, recipient_email, err)
            if raise_exception:
                raise
            return False
        return True

