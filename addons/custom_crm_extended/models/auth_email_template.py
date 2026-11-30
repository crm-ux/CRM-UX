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
    active_company_name = fields.Char(string='Active Company Name', compute='_compute_active_branding')
    active_company_logo = fields.Binary(string='Active Company Logo', compute='_compute_active_branding')

    def _compute_active_branding(self):
        comp = self.env.company
        c_name = comp.name if comp and comp.name else ''
        c_logo = comp.logo if comp and comp.logo else False
        for rec in self:
            rec.active_company_name = rec.company_name or c_name
            rec.active_company_logo = rec.custom_logo or c_logo

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        comp = self.env.company
        if comp:
            if 'company_name' in fields_list and not res.get('company_name'):
                res['company_name'] = comp.name or ''
            if 'custom_logo' in fields_list and not res.get('custom_logo') and comp.logo:
                res['custom_logo'] = comp.logo
        return res

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        """Auto-populate company_name and custom_logo on read if they were created empty."""
        records = super().search_read(domain=domain, fields=fields, offset=offset, limit=limit, order=order)
        comp = self.env.company
        if comp:
            for r in records:
                if 'company_name' in r and not r.get('company_name'):
                    r['company_name'] = comp.name or ''
                if 'custom_logo' in r and not r.get('custom_logo') and comp.logo:
                    r['custom_logo'] = comp.logo
        return records

    def read(self, fields=None, load='_classic_read'):
        """Ensure form view read delivers company name and logo even if database column was empty."""
        # Auto-write logo to DB if empty so Odoo's /web/image HTTP controller finds binary data
        comp = self.env.company
        if comp and comp.logo:
            for rec in self:
                if not rec.custom_logo:
                    rec.sudo().write({'custom_logo': comp.logo})
        res = super().read(fields=fields, load=load)
        if comp:
            for r in res:
                if 'company_name' in r and not r.get('company_name'):
                    r['company_name'] = comp.name or ''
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

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        company = self.env.company
        if company:
            if 'company_name' in fields_list and not res.get('company_name'):
                res['company_name'] = company.name or ''
            if 'custom_logo' in fields_list and not res.get('custom_logo') and company.logo:
                res['custom_logo'] = company.logo
        return res

