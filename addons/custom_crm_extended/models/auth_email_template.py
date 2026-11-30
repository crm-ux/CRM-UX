# -*- coding: utf-8 -*-
from odoo import models, fields, api
import base64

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

    def _compute_display_logo(self):
        comp = self.env.company
        c_logo = comp.logo if comp and comp.logo else False
        for rec in self:
            rec.display_logo = rec.custom_logo or c_logo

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

    def read(self, fields=None, load='_classic_read'):
        """Ensure form view read delivers company name and logo even if database column was empty."""
        res = super().read(fields=fields, load=load)
        comp = self.env.company
        if comp:
            for r in res:
                if 'company_name' in r and not r.get('company_name'):
                    r['company_name'] = comp.name or ''
                if 'display_logo' in r and not r.get('display_logo') and comp.logo:
                    r['display_logo'] = comp.logo
                if 'custom_logo' in r and not r.get('custom_logo') and comp.logo:
                    r['custom_logo'] = comp.logo
        return res

    # Content Fields
    heading = fields.Char(string='Email Heading / Title', required=True)
    body_text = fields.Text(string='Email Message / Body Text', required=True)
    
    show_user_id = fields.Boolean(string='Display User ID / Login Key', default=True,
                                  help='If checked, displays the user login / key username in the email body.')
    user_id_label = fields.Char(string='User ID Label', default='User ID / Login')
    
    button_label = fields.Char(string='Button Text')
    button_color = fields.Char(string='Button Color', default='#1a3d6e')
    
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
    preview_html = fields.Html(string='Live Email Preview', compute='_compute_preview_html')

    @api.depends('name', 'subject', 'company_name', 'heading', 'body_text', 'show_user_id', 'user_id_label',
                 'button_label', 'button_color', 'footer_text', 'custom_logo')
    def _compute_preview_html(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
        company = self.env.company
        default_company_name = company.name if company and company.name else ''

        for rec in self:
            active_comp_name = rec.company_name or default_company_name

            # Header image / Logo HTML - always show the custom logo or company logo
            if rec.custom_logo:
                img_src = f"/web/image?model=auth.email.template&id={rec.id}&field=custom_logo"
                logo_html = f'<img src="{img_src}" style="max-height: 55px; max-width: 220px; object-fit: contain; display: inline-block;" alt="{active_comp_name}"/>'
            elif company and company.logo:
                img_src = f"/web/image?model=res.company&id={company.id}&field=logo"
                logo_html = f'<img src="{img_src}" style="max-height: 55px; max-width: 220px; object-fit: contain; display: inline-block;" alt="{active_comp_name}"/>'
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

            # Action Button
            btn_html = ''
            if rec.button_label:
                btn_color = rec.button_color or '#1a3d6e'
                btn_html = f'''
                <div style="text-align: center; margin: 26px 0;">
                    <a href="javascript:void(0)" style="background: {btn_color}; color: #FFFFFF !important; text-decoration: none; padding: 13px 32px; border-radius: 6px; font-weight: 600; font-size: 14px; display: inline-block; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                        {rec.button_label}
                    </a>
                </div>
                '''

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

    def render_email_content(self, user, action_url=''):
        """Renders dynamic email subject and HTML body for a specific user and company."""
        self.ensure_one()
        company = user.company_id or self.env.company
        comp_name = self.company_name or (company.name if company else 'CRM')
        
        # Base URL for logo and links
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        
        # Logo HTML: Embed as base64 data URI so email clients (Gmail, Outlook) render it instantly without blocked external HTTP requests
        logo_data = self.custom_logo or (company and company.logo)
        if logo_data:
            if isinstance(logo_data, bytes):
                logo_b64 = logo_data.decode('utf-8')
            else:
                logo_b64 = str(logo_data)
            # Detect mime type or default to image/png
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

        # Action Button
        btn_html = ''
        if self.button_label and action_url:
            btn_color = self.button_color or '#1a3d6e'
            btn_html = f'''
            <div style="text-align: center; margin: 26px 0;">
                <a href="{action_url}" style="background: {btn_color}; color: #FFFFFF !important; text-decoration: none; padding: 13px 32px; border-radius: 6px; font-weight: 600; font-size: 14px; display: inline-block; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                    {self.button_label}
                </a>
            </div>
            '''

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
        }

