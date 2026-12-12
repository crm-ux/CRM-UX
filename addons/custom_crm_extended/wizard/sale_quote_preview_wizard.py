# -*- coding: utf-8 -*-

def _indian_format(n):
    """Format number in Indian style: 1,00,000"""
    n = int(n)
    s = str(n)
    if len(s) <= 3:
        return s
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while len(rest) > 2:
        parts.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.append(rest)
    parts.reverse()
    return ','.join(parts) + ',' + last3

import re
from odoo import api, fields, models
from odoo.tools import html2plaintext
from markupsafe import Markup


class SaleQuotePreviewWizard(models.TransientModel):
    _name = 'sale.quote.preview.wizard'
    _description = 'Editable Quotation Preview Wizard'

    order_id = fields.Many2one('sale.order', string='Quotation', required=True, readonly=True)
    x_gst_included = fields.Boolean(string='Include GST', default=True)
    signature_photo = fields.Binary(string='Signature Photo')
    seller_name = fields.Char(string='Seller / Company Name')
    buyer_name = fields.Char(string='Party Name')
    contact_person = fields.Char(string='Contact Person')
    contact_function = fields.Char(string='Job Title / Designation')
    quote_name = fields.Char(string='Quotation No.')
    quote_date = fields.Date(string='Quotation Date')
    valid_until = fields.Date(string='Valid Upto')
    subject = fields.Char(string='Subject')
    best_offer_for = fields.Char(string='Best Offer For', help='Text after best offer for in the intro paragraph')

    company_logo = fields.Binary(string='Company Logo')
    document_html = fields.Html(string='Editable Quote Content')
    x_table_html = fields.Html(string='Commercial Table HTML')
    x_terms_html = fields.Html(string='Terms HTML')
    technical_specs_html = fields.Html(string='Technical Specifications')
    selected_term_ids = fields.Many2many(
        'sale.terms.condition',
        'sale_quote_wizard_terms_rel',
        'wizard_id', 'term_id',
        string='Terms & Conditions',
        default=lambda self: self.env['sale.terms.condition'].search([], order='sequence, id')
    )
    quote_image_ids = fields.Many2many(
        'ir.attachment', 'sale_quote_wizard_image_rel',
        'wizard_id', 'attachment_id',
        string='Quote Images'
    )



    terms_html_widget = fields.Html(
        string='Terms Selection',
        store=True,
    )

    @api.depends('selected_term_ids')
    def _compute_terms_html(self):
        for rec in self:
            company_id = rec.order_id.company_id.id if rec.order_id else self.env.company.id
            domain = ['|', ('company_id', '=', False), ('company_id', '=', company_id)]
            all_terms = self.env['sale.terms.condition'].search(domain, order='sequence, id')
            html = '<div class="o_terms_checkboxes">'
            for term in all_terms:
                checked = 'checked' if term in rec.selected_term_ids else ''
                html += '''<div style="margin:4px 0;">
                    <input type="checkbox" data-term-id="%s" %s style="margin-right:8px; accent-color: #0b3d91 !important; width: 16px; height: 16px; cursor: pointer;"/>
                    <label style="font-size:13px; cursor: pointer;">%s</label>
                </div>''' % (term.id, checked, term.name)
            html += '</div>'
            rec.terms_html_widget = html





    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        order = self.env['sale.order'].browse(self.env.context.get('default_order_id'))
        if not order:
            return res
        # Restore draft term selection if saved, else default to all terms for this order's company
        domain = ['|', ('company_id', '=', False), ('company_id', '=', order.company_id.id)]
        all_terms = self.env['sale.terms.condition'].search(domain, order='sequence, id')
        # has_draft: True if any draft field has been saved before
        has_draft = bool(order.x_draft_term_ids or order.x_draft_quote_name or order.x_draft_best_offer or order.x_draft_tech_specs)
        import logging
        _log = logging.getLogger(__name__)
        _log.warning('DRAFT DEBUG: order=%s has_draft=%s x_draft_quote_name=%s x_draft_valid_until=%s', order.name, has_draft, order.x_draft_quote_name, order.x_draft_valid_until)
        if order.x_draft_term_ids:
            res['selected_term_ids'] = [(6, 0, order.x_draft_term_ids.ids)]
        elif all_terms:
            res['selected_term_ids'] = [[6, 0, all_terms.ids]]
        # Use saved draft GST if a draft exists, else fall back to order setting
        gst_on = order.x_gst_included

        rows = ''
        for idx, line in enumerate(order.order_line.filtered(lambda l: not l.display_type), 1):
            part_no = line.x_product_code or line.product_id.default_code or ''
            note = (line.x_notes if hasattr(line, 'x_notes') and line.x_notes else '')
            hsn = line.product_id.l10n_in_hsn_code or ''
            make = line.x_make or ''
            unit_price = line.price_unit or 0
            discount_pct = (line.discount or 0)
            disc_amount = unit_price * discount_pct / 100
            after_discount = unit_price - disc_amount
            qty = line.product_uom_qty or 0
            amount = line.price_subtotal or 0

            # Tax
            tax_str = ''
            for tax in line.tax_ids:
                tname = (tax.name or '').upper()
                tax_str += '%s(%s%%) ' % (tname, int(tax.amount))
            tax_str = tax_str.strip() or '-'

            # Discount
            if discount_pct:
                disc_str = '(%s%%)=%s' % (int(discount_pct), int(disc_amount)) if discount_pct else '-'
            else:
                disc_str = '-'

            # Description
            desc_html = line.x_product_name or line.product_id.name or ''
            if part_no:
                desc_html += '<br/><small style="color:#666;">Part No: %s</small>' % part_no
            if make:
                desc_html += '<br/><small style="color:#555;">Make: %s</small>' % make
            if note:
                desc_html += '<br/><small style="color:#888;font-style:italic;">Note: %s</small>' % note

            # Image
            img_html = ''
            if line.product_id.image_128:
                img_b64 = line.product_id.image_128.decode('utf-8') if isinstance(line.product_id.image_128, bytes) else line.product_id.image_128
                img_html = ""

            tax_cell = '<td style="text-align:center;" contenteditable="true">%s</td>' % tax_str if gst_on else ''

            rows += (
                '<tr>'
                '<td style="text-align:center;white-space:nowrap;">%s</td>'
                '<td>%s%s</td>'
                '<td style="text-align:center;white-space:nowrap;">%s</td>'
                '<td style="text-align:right;" contenteditable="false">%s</td>'
                '<td style="text-align:right;" contenteditable="false">%s</td>'
                '<td style="text-align:right;" contenteditable="false">%s</td>'
                '<td style="text-align:right;" contenteditable="false">%s</td>'
                '<td style="text-align:right;" contenteditable="false">%s</td>'
                '</tr>'
            ) % (idx, desc_html, img_html, hsn, int(unit_price), disc_str, int(after_discount), int(qty), int(amount))

        # Technical Specs Page
        tech_rows = ''
        for idx, line in enumerate(order.order_line.filtered(lambda l: not l.display_type), 1):
            if line.x_technical_specs:
                pname = line.x_product_name or line.product_id.name or ''
                tech_rows += (
                    '<h4>%s. %s</h4>'
                    '<p>%s</p>'
                ) % (idx, pname, line.x_technical_specs.replace('\n', '<br/>'))

        # Images Page
        img_rows = ''
        for idx, line in enumerate(order.order_line.filtered(lambda l: not l.display_type), 1):
            img_src = ''
            if line.x_product_image:
                img_b64 = line.x_product_image.decode('utf-8') if isinstance(line.x_product_image, bytes) else line.x_product_image
                img_src = '<img src="data:image/png;base64,%s" style="max-width:300px;max-height:300px;"/>' % img_b64
            elif line.product_id.image_1920:
                img_b64 = line.product_id.image_1920.decode('utf-8') if isinstance(line.product_id.image_1920, bytes) else line.product_id.image_1920
                img_src = '<img src="data:image/png;base64,%s" style="max-width:300px;max-height:300px;"/>' % img_b64
            if img_src:
                pname = line.x_product_name or line.product_id.name or ''
                img_rows += '<div style="margin-bottom:20px;"><h4>%s</h4>%s</div>' % (pname, img_src)

        # Get product categories from linked opportunity only
        product_cats = self.env.context.get('best_offer_for', '')
        if not product_cats:
            if order.opportunity_id and order.opportunity_id.x_product_category_ids:
                product_cats = ', '.join(order.opportunity_id.x_product_category_ids.mapped('name'))

        tax_th = '<th style="text-align:center;">Tax</th>' if gst_on else ''
        tax_amount_row = ''

        # Logo
        logo_html = ''
        if order.company_id.logo:
            logo_b64 = order.company_id.logo.decode('utf-8') if isinstance(order.company_id.logo, bytes) else order.company_id.logo
            logo_html = '<img src="data:image/png;base64,%s" style="max-height:80px;"/>' % logo_b64

        intro_text = self.env['ir.config_parameter'].sudo().get_param('sale.quote.intro.template', 'With reference to your discussion with the undersigned as regards your subject requirement, we are pleased to quote our best offer for')
        # INTRO section (header info, before table)
        intro_html = (
            '<p style="font-size:11px;margin-top:10px;"><b>To,</b></p>'
            '<p style="font-size:11px;margin:2px 0;">%s</p>'
            '<p style="margin:2px 0;">%s</p>'
            '<p style="margin:2px 0;">%s</p>'
            '<p style="margin:2px 0;">%s</p>'
            '<br/>'
            '<p style="font-size:11px;margin-bottom:10px;"><b>Subject:</b> Quotation for Products / Services</p>'
            '<br/>'
            '<p style="font-size:11px;">Dear Sir,</p>'
            '<p>%s</p>'
        ) % (
            order.partner_id.name or '',
            order.partner_id.city or '',
            order.partner_id.email or '',
            order.partner_id.phone or '',
            intro_text,
        )

        # TABLE section (commercial table + totals) - keep on its own page
        table_html = (
            '<div style="' + ('page-break-before:always;' if (bool(re.sub(r'<[^>]+>', '', str(self.technical_specs_html or '')).strip()) or bool(self.quote_image_ids)) else '') + 'padding:40px 0 10px 0;">'
            '<p style="text-align:center;font-size:15px;font-weight:bold;margin:0 0 12px 0;padding:8px 0;">Quotation</p>'
            '<table border="1" cellpadding="6" cellspacing="0" style="width:100%%;border-collapse:collapse;font-size:11px;page-break-inside:avoid;" contenteditable="false">'
            '<thead><tr style="background:#f0f0f0;">'
            '<th style="text-align:center;width:55px;white-space:nowrap;">SR No.</th>'
            '<th style="text-align:left;">Item Description</th>'
            '<th style="text-align:center;">HSN</th>'
            '<th style="text-align:right;">Unit Price</th>'
            '<th style="text-align:right;">Discount</th>'
            '<th style="text-align:right;">After Discount</th>'
            '<th style="text-align:right;">Qty</th>'
            '<th style="text-align:right;">Amount</th>'
            '</tr></thead>'
            '<tbody>%s'
            '<tr><td colspan="5" style="text-align:right;border:none;"><b>Gross Total Amount INR:</b></td>'
            '<td style="text-align:right;border:1px solid #000;"><b>%s</b></td></tr>'
            '%s'
            '<tr><td colspan="5" style="text-align:right;border:none;"><b>Net Total Amount INR:</b></td>'
            '<td style="text-align:right;border:1px solid #000;"><b>%s</b></td></tr>'
            '</tbody>'
            '</table>'
            '</div>'
        ) % (
            rows,
            _indian_format(order.amount_untaxed),
            tax_amount_row,
            _indian_format(order.amount_total),
        )

        # TERMS section
        terms_content = str(order.note or '')
        # Footer: selected company's address
        cp = order.company_id.partner_id
        addr_parts = [p for p in [cp.street, cp.street2, cp.city,
                                   cp.state_id.name if cp.state_id else '',
                                   cp.zip, cp.country_id.name if cp.country_id else ''] if p]
        addr_line = ', '.join(addr_parts)
        contact_parts = []
        if cp.phone:
            contact_parts.append('Phone: %s' % cp.phone)
        if cp.email:
            contact_parts.append('Email: %s' % cp.email)
        contact_line = ' | '.join(contact_parts)
        footer_html = ''  # Address shown in sidebar only
        terms_html = (
            '<div style="margin-top:20px;">'
            '<h3 style="text-align:center;font-size:11px;font-weight:bold;margin:12px 0 10px 0;">Terms &amp; Conditions</h3>'
            '<div style="font-size:11px;line-height:1.6;">%s</div>'
            '%s'
            '</div>'
        ) % (terms_content, footer_html)

        html = intro_html  # default_get only needs intro for initial preview

        _unused = (
            rows, _indian_format(order.amount_untaxed), tax_amount_row, _indian_format(order.amount_total), order.note or ''
        )

        # Build tech specs section
        tech_section = ''
        if tech_rows:
            tech_section = (
                '<div style="margin-top:20px;">'
                '<div style="text-align:right;">%s</div>'
                '<h2>Technical Specifications</h2>%s'
                '</div>'
            ) % (logo_html, tech_rows)

        # Build images section
        img_section = ''
        if img_rows:
            img_section = (
                '<div style="margin-top:20px;">'
                '<div style="text-align:right;">%s</div>'
                '%s'
                '</div>'
            ) % (logo_html, img_rows)

        res.update({
            'order_id': order.id,
            'x_gst_included': gst_on,
            'signature_photo': order.x_draft_signature_photo or (order.user_id.x_signature_card if order.user_id else False) or order._get_default_signature_card(),
            'seller_name': order.company_id.name or '',
            'buyer_name': order.x_draft_buyer_name or order.partner_id.name or '',
            'contact_person': order.x_draft_contact_person or (order.x_contact_person_id.name if order.x_contact_person_id else False) or order.x_contact_person or (order.opportunity_id.contact_name if order.opportunity_id else '') or '',
            'contact_function': order.x_draft_contact_function or (order.x_contact_person_id.function if order.x_contact_person_id else False) or (order.opportunity_id.function if order.opportunity_id else '') or '',
            'quote_name': order.x_draft_quote_name or order.name or '',
            'quote_date': order.x_draft_quote_date or (order.date_order.date() if order.date_order else fields.Date.today()),
            'valid_until': order.x_draft_valid_until or order.validity_date,
            'subject': (order.x_draft_subject.strip() if (order.x_draft_subject and order.x_draft_subject.strip() != 'Quotation for Products / Services') else False) or (f"Quotation for {order.opportunity_id.name}" if order.opportunity_id else False) or 'Quotation for Products / Services',
            'company_logo': order.company_id.logo,
            'document_html': Markup(html),
            'x_table_html': table_html,
            'x_terms_html': terms_html,
            'technical_specs_html': getattr(order, 'x_draft_tech_specs', None) or False,
            'quote_image_ids': [(6, 0, getattr(order, 'x_draft_image_ids', self.env['ir.attachment']).ids)],
        })
        return res

    def action_save_draft(self):
        self.ensure_one()
        order = self.order_id
        if not order:
            return
        # Save selected terms to order note
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            order.sudo().write({'note': '<ol>%s</ol>' % items})
        vals = {
            'x_draft_tech_specs': self.technical_specs_html,
            'x_draft_best_offer': self.best_offer_for,
            'x_draft_gst_included': self.x_gst_included,
            'x_draft_valid_until': self.valid_until,
            'x_draft_term_ids': [(6, 0, self.selected_term_ids.ids)],
            'x_draft_quote_name': self.quote_name,
            'x_draft_contact_person': self.contact_person,
            'x_draft_contact_function': self.contact_function,
            'x_draft_subject': self.subject,
            'x_draft_quote_date': self.quote_date,
            'x_draft_buyer_name': self.buyer_name,
            'x_draft_signature_photo': self.signature_photo,
        }
        import logging
        logging.getLogger(__name__).warning('SAVE_DRAFT_DEBUG: order_id=%s signature_photo present=%s len=%s', order.id, bool(self.signature_photo), len(self.signature_photo) if self.signature_photo else 0)
        order.sudo().write(vals)
        self.env.cr.execute("SELECT (x_draft_signature_photo IS NOT NULL) FROM sale_order WHERE id = %s", (order.id,))
        raw_result = self.env.cr.fetchone()
        logging.getLogger(__name__).warning('SAVE_DRAFT_DEBUG_RAW_SQL: order_id=%s raw_has_val=%s', order.id, raw_result)
        if hasattr(order, 'x_draft_image_ids'):
            vals['x_draft_image_ids'] = [(6, 0, self.quote_image_ids.ids)]
        order.sudo().write(vals)
        # Reopen wizard keeping all state + show notification
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.quote.preview.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'flags': {'mode': 'edit'},
            'context': {
                'default_order_id': order.id,
                'show_notification': 'Draft Saved!',
            },
        }

    def action_add_technical_specs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Technical Specifications',
            'res_model': 'sale.quote.preview.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('custom_crm_extended.view_quote_tech_specs_form').id,
            'target': 'new',
        }

    def action_save_and_reopen(self):
        self.ensure_one()
        self._rebuild_document_html()
        # Reopen the main preview wizard keeping state
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.quote.preview.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'flags': {'mode': 'edit'},
        }


    def _style_html_tables(self, html_content):
        """Add proper border and styling to all tables in HTML content"""
        from markupsafe import Markup
        import re
        html_str = str(html_content)
        # Style table tags
        html_str = re.sub(
            r'<table(?![^>]*style)[^>]*>',
            '<table style="width:100%;border-collapse:collapse;font-size:11px;margin-bottom:10px;" border="1" cellpadding="6" cellspacing="0">',
            html_str
        )
        # Style th tags
        html_str = re.sub(
            r'<th(?![^>]*style)[^>]*>',
            '<th style="background:#f0f0f0;border:1px solid #ccc;padding:6px;text-align:left;font-weight:bold;">',
            html_str
        )
        # Style td tags
        html_str = re.sub(
            r'<td(?![^>]*style)[^>]*>',
            '<td style="border:1px solid #ccc;padding:6px;text-align:left;">',
            html_str
        )
        return Markup(html_str)

    def _rebuild_document_html(self):
        from markupsafe import Markup
        order = self.order_id
        if not order:
            return

        comp = order.company_id
        p = order.partner_id

        # ── LOGO ──
        logo_html = ''
        if comp.logo:
            b64 = comp.logo.decode('utf-8') if isinstance(comp.logo, bytes) else comp.logo
            logo_html = '<img src="data:image/png;base64,%s" style="max-height:70px;max-width:200px;object-fit:contain;"/>' % b64

        # ── SUBJECT / INTRO ──
        subject = self.subject or 'Quotation for Products / Services'
        best_offer = self.best_offer_for or ''
        intro_text = self.env["ir.config_parameter"].sudo().get_param(
            "sale.quote.intro.template",
            "With reference to your discussion with the undersigned as regards your subject requirement, we are pleased to quote our best offer for"
        )

        # ── ADDRESS LINES ──
        addr_parts = [x for x in [
            p.street or '',
            p.street2 or '',
            ('%s %s' % (p.city or '', p.zip or '')).strip(),
            p.state_id.name if p.state_id else '',
        ] if x]
        addr_html = ''.join('<p style="margin:0 0 1px 0;font-size:11px;">%s</p>' % a for a in addr_parts)
        # Determine effective Phone and Email (prioritize Contact Person -> Lead -> Company)
        cp = order.x_contact_person_id
        lead = order.opportunity_id
        eff_phone = (
            (getattr(cp, 'mobile', '') or getattr(cp, 'phone', '')) if cp else ''
        ) or (
            (getattr(lead, 'x_mobile', '') or getattr(lead, 'phone', '')) if lead else ''
        ) or getattr(p, 'phone', '') or getattr(p, 'mobile', '') or ''

        eff_email = (
            cp.email if cp else ''
        ) or (
            lead.email_from if lead else ''
        ) or p.email or ''

        if eff_phone:
            addr_html += '<p style="margin:0 0 1px 0;font-size:11px;">Ph: %s</p>' % eff_phone
        if eff_email:
            addr_html += '<p style="margin:0 0 1px 0;font-size:11px;">Email: %s</p>' % eff_email

        # ── PAGE 1: INTRO ──
        _pdf_date = self.quote_date or (order.date_order.date() if order.date_order else fields.Date.today())
        _pdf_date_str = _pdf_date.strftime('%d/%m/%Y')
        intro_html = (
            '<div style="font-family:Calibri,sans-serif;font-size:11px;line-height:1.6;color:#222;margin-top:0;">'
            '<div style="overflow:hidden;margin-bottom:12px;">'
            '<span style="float:left;font-weight:bold;">Quotation No: %s</span>'
            '<span style="float:right;font-weight:bold;">Date: %s</span>'
            '</div>'
            '<div style="clear:both;"></div>'
            ) % (self.quote_name or order.name or '', _pdf_date_str)
        intro_html += (
            '<p style="margin:0 0 3px 0;"><b>To,</b></p>'
            + ('<p style="margin:0 0 1px 0;">%s</p>' % self.contact_person if self.contact_person else '')
            + '<p style="margin:0 0 1px 0;font-weight:bold;">%s</p>' % (p.name or '')

            + addr_html
            + '<br/>'
            + '<p style="margin:6px 0;"><b>Subject:</b> %s</p>' % subject
            + '<br/>'
            + '<p style="margin:4px 0;">Dear Sir,</p>'
            + '<p style="margin:6px 0;">%s%s</p>' % (intro_text, (' ' + best_offer + '.') if best_offer else '.')
            + '</div>'
        )
        # ── TECH SPECS ──
        tech_html = ''
        # Check if technical specs has actual content (not just empty HTML)
        _tech_text = self.technical_specs_html or ''
        import re as _re
        _tech_clean = _re.sub(r'<[^>]+>', '', str(_tech_text)).strip()
        if self.technical_specs_html and _tech_clean:
            from markupsafe import Markup as _M
            styled = self._style_html_tables(self.technical_specs_html)
            tech_html = (
                '<div style="page-break-before:always;margin-top:16px;font-family:Calibri,sans-serif;font-size:11px;">'
                '<p style="font-weight:bold;font-size:11px;margin:10px 0 16px 0;">Technical Specifications</p><br/>'
                + str(styled)
                + '</div>'
            )

        # ── IMAGES ──
        img_html = ''
        if self.quote_image_ids:
            imgs = ''
            for att in self.quote_image_ids:
                if att.datas:
                    b64 = att.datas.decode('utf-8') if isinstance(att.datas, bytes) else att.datas
                    imgs += (
                        '<div style="display:inline-block;width:47%%;margin:1%%;vertical-align:top;text-align:center;">'
                        '<img src="data:image/png;base64,%s" style="max-width:100%%;max-height:220px;border:1px solid #ddd;padding:3px;"/>'
                        '</div>'
                    ) % b64
            if imgs:
                img_html = '<div style="margin-top:12px;">%s</div>' % imgs

        # ── CHECK DISCOUNT FOR PDF TABLE ──
        order_lines_pdf = order.order_line
        has_discount_pdf = any(l.discount for l in order_lines_pdf)
        has_overall_disc = getattr(order, 'x_flat_discount_pct', 0) or 0

        # Build PDF rows
        rows = ''
        idx2 = 0
        # Collect notes per product line
        note_map = {}
        prev_product_line = None
        annexure_tables_pdf = []
        for line in order_lines_pdf:
            if line.display_type in ('line_note', 'note', 'line_section', 'section'):
                if prev_product_line is not None:
                    note_map.setdefault(prev_product_line, []).append(line.name or '')
            else:
                prev_product_line = line.id

        # Dynamic column widths synchronized across colgroup, <th> and <td>
        # Dynamic column widths synchronized across colgroup, <th> and <td>
        if has_discount_pdf:
            c_widths = ['7%', '39%', '13%', '6%', '11%', '12%', '12%']
            colgroup_html = '<colgroup>' + ''.join('<col style="width:%s;"/>' % w for w in c_widths) + '</colgroup>'
            th_html = (
                '<th style="width:7%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">SR.</th>'
                '<th style="width:39%;padding:6px 6px;text-align:left;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;">Item Description</th>'
                '<th style="width:13%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">HSN</th>'
                '<th style="width:6%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Qty</th>'
                '<th style="width:11%;padding:6px 4px;text-align:right;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Unit Price</th>'
                '<th style="width:12%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Disc %</th>'
                '<th style="width:12%;padding:6px 4px;text-align:right;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Amount</th>'
            )
        else:
            c_widths = ['7%', '50%', '13%', '6%', '12%', '12%']
            colgroup_html = '<colgroup>' + ''.join('<col style="width:%s;"/>' % w for w in c_widths) + '</colgroup>'
            th_html = (
                '<th style="width:7%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">SR.</th>'
                '<th style="width:50%;padding:6px 6px;text-align:left;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;">Item Description</th>'
                '<th style="width:13%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">HSN</th>'
                '<th style="width:6%;padding:6px 2px;text-align:center;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Qty</th>'
                '<th style="width:12%;padding:6px 4px;text-align:right;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Unit Price</th>'
                '<th style="width:12%;padding:6px 4px;text-align:right;border:1px solid #000;background:#D9E1F2;color:#000;font-size:10px;white-space:nowrap;">Amount</th>'
            )

        annexure_tables_pdf = []
        for line in order_lines_pdf:
            if line.display_type:
                continue
            idx2 += 1
            part_no = line.x_product_code or line.product_id.default_code or ''
            note = line.x_notes if hasattr(line, 'x_notes') and line.x_notes else ''
            hsn = line.product_id.l10n_in_hsn_code or ''
            make = line.x_make or ''
            unit_price = line.price_unit or 0
            discount_pct = (line.discount or 0)
            qty = int(line.product_uom_qty or 0)
            amount = line.price_subtotal or 0
            desc = line.x_product_name or line.product_id.product_tmpl_id.with_context(lang='en_US').name or ''
            if part_no: desc += '<br/><b>Part No:</b> %s' % part_no
            extra_name_lines = [l.strip() for l in (line.name or '').split('\n')[1:] if l.strip()]
            if extra_name_lines:
                desc += '<br/><b>Description:</b> %s' % '<br/>'.join(extra_name_lines)
            if make: desc += '<br/><b>Make:</b> %s' % make
            notes_list = note_map.get(line.id, [])
            table_html = ''
            clean_notes = []
            for n in notes_list:
                n_str = str(n or '')
                if '<table' in n_str and '</table>' in n_str:
                    import re as _re_tbl
                    t_match = _re_tbl.search(r'<table[^>]*>.*?</table>', n_str, flags=_re_tbl.IGNORECASE | _re_tbl.DOTALL)
                    if t_match:
                        table_html = t_match.group(0)
                        n_rest = n_str.replace(table_html, '').strip()
                        if n_rest:
                            clean_notes.append(n_rest)
                    else:
                        clean_notes.append(n_str)
                else:
                    clean_notes.append(n_str)

            line_bin = line.with_context(bin_size=False)
            prod_bin = line.product_id.with_context(bin_size=False) if line.product_id else False
            tmpl_bin = line.product_id.product_tmpl_id.with_context(bin_size=False) if (line.product_id and line.product_id.product_tmpl_id) else False
            main_img = (
                line_bin.x_product_image
                or (prod_bin and (prod_bin.image_128 or prod_bin.image_1920))
                or (tmpl_bin and (tmpl_bin.image_128 or tmpl_bin.image_1920))
            )
            all_imgs = [main_img] if main_img else []
            raw_desc = (tmpl_bin.description if tmpl_bin else '') or (prod_bin.description if prod_bin else '') or ''

            if not table_html and raw_desc and ('<table' in raw_desc and '</table>' in raw_desc):
                import re as _re_tbl
                t_match = _re_tbl.search(r'<table[^>]*>.*?</table>', raw_desc, flags=_re_tbl.IGNORECASE | _re_tbl.DOTALL)
                if t_match:
                    table_html = t_match.group(0)

            if clean_notes:
                desc += '<br/><b>Description:</b>'
                for n in clean_notes:
                    desc += '<br/><i style="color:#333;">%s</i>' % (n or '').replace('\n', '<br/>')
            if raw_desc:
                import re as _re_img
                seen_ids = set()
                for m_id in _re_img.findall(r'(?:data-attachment-id="|/web/image/)(\d+)', str(raw_desc)):
                    aid = int(m_id)
                    if aid in seen_ids:
                        continue
                    seen_ids.add(aid)
                    att = self.env['ir.attachment'].sudo().browse(aid).with_context(bin_size=False)
                    if att.exists() and att.datas:
                        all_imgs.append(att.datas)
            if all_imgs:
                desc += '<br/><div style="margin-top:4px;">'
                for im_b64 in all_imgs:
                    im_str = im_b64.decode('utf-8') if isinstance(im_b64, bytes) else str(im_b64)
                    desc += '<img src="data:image/png;base64,%s" style="max-width:77px;max-height:77px;margin:2px 6px 2px 0;display:inline-block;vertical-align:top;object-fit:contain;"/>' % im_str
                desc += '</div>'
            if has_discount_pdf:
                disc_str = '(%s%%)' % int(discount_pct) if discount_pct else '-'
                rows += ('<tr>'
                         '<td style="width:7%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:39%%;padding:5px 6px;border:1px solid #000;vertical-align:top;word-break:break-word;">%s</td>'
                         '<td style="width:13%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:6%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:11%%;text-align:right;padding:5px 4px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:12%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:12%%;text-align:right;padding:5px 4px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '</tr>') % (idx2, desc, hsn, qty, _indian_format(unit_price), disc_str, _indian_format(amount))
            else:
                rows += ('<tr>'
                         '<td style="width:7%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:50%%;padding:5px 6px;border:1px solid #000;vertical-align:top;word-break:break-word;">%s</td>'
                         '<td style="width:13%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:6%%;text-align:center;padding:5px 2px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:12%%;text-align:right;padding:5px 4px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '<td style="width:12%%;text-align:right;padding:5px 4px;border:1px solid #000;vertical-align:top;white-space:nowrap;">%s</td>'
                         '</tr>') % (idx2, desc, hsn, qty, _indian_format(unit_price), _indian_format(amount))

            if table_html:
                from bs4 import BeautifulSoup as _BS
                soup_pdf = _BS(table_html, 'html.parser')
                tbl_pdf = soup_pdf.find('table')
                if tbl_pdf:
                    tbl_pdf['style'] = 'width:100% !important;border-collapse:collapse;margin:4px 0;background:#ffffff;table-layout:fixed;'
                    trs = tbl_pdf.find_all('tr')
                    if trs:
                        max_c = max(len(tr.find_all(['td', 'th'])) for tr in trs)
                        for tr_el in trs:
                            c_list = tr_el.find_all(['td', 'th'])
                            for c_i, c_el in enumerate(c_list):
                                existing_s = c_el.get('style', '')
                                if max_c == 2:
                                    w_style = 'width:30% !important;font-weight:600;background:#F8FAFC;' if c_i == 0 else 'width:70% !important;'
                                else:
                                    c_pct = int(100 / max_c)
                                    w_style = f'width:{c_pct}% !important;'
                                c_el['style'] = f'border:1px solid #cbd5e1;padding:4px 8px;line-height:1.25;vertical-align:middle;{w_style}' + existing_s
                                for p_el in c_el.find_all('p'):
                                    p_el['style'] = 'margin:0;padding:0;line-height:1.25;'
                    sub_table_styled = str(tbl_pdf)
                else:
                    sub_table_styled = table_html

                prod_title = line.x_product_name or line.product_id.product_tmpl_id.with_context(lang='en_US').name or 'Product'
                annexure_tables_pdf.append((prod_title, sub_table_styled))

        # Overall discount totals
        totals_html = '<p style="margin:4px 0;">Gross Total Amount INR: <b>%s</b></p>' % int(order.amount_untaxed)
        if has_overall_disc:
            disc_overall = order.amount_untaxed * has_overall_disc / 100
            totals_html += '<p style="margin:4px 0;">Discount (%s%%): %s</p>' % (int(has_overall_disc), int(disc_overall))
        net = order.amount_untaxed - (order.amount_untaxed * has_overall_disc / 100) if has_overall_disc else order.amount_untaxed
        totals_html += '<p style="margin:4px 0;font-size:14px;font-weight:bold;border-top:2px solid #333;padding-top:6px;">Net Total Amount INR: %s</p>' % int(net)

        col = 7 if has_discount_pdf else 6
        original_amount = sum(l.price_unit * l.product_uom_qty for l in order.order_line.filtered(lambda x: not x.display_type))
        untaxed = order.amount_untaxed
        overall_disc_pct = getattr(order, 'x_flat_discount_pct', 0) or 0
        flat_disc = getattr(order, 'x_flat_discount', 0) or 0
        overall_disc_amt = untaxed * overall_disc_pct / 100 if overall_disc_pct else 0
        net = max(0.0, untaxed - overall_disc_amt - flat_disc)

        # Get unique tax rates
        tax_rates = set()
        for line in order.order_line.filtered(lambda x: not x.display_type):
            for tax in line.tax_ids:
                tax_rates.add(float(tax.amount))
        total_tax_rate = sum(tax_rates)

        gst_on = self.x_gst_included
        # Calculate GST matching the Sales Order page (order.amount_tax or standard tax on subtotal)
        gst_amt = float(order.amount_tax) if (gst_on and order.amount_tax) else (untaxed * total_tax_rate / 100 if (gst_on and tax_rates) else 0.0)
        # Grand total = net + GST matching sales order page
        grand_total = net + gst_amt if gst_on else net

        # Totals as closing rows inside the table: Gross, Overall Discount, Discount, GST, Final Total
        totals_rows = ''
        line_disc_amt = original_amount - untaxed
        has_any_disc = (line_disc_amt > 0.01) or bool(overall_disc_pct) or bool(flat_disc)

        if has_any_disc:
            totals_rows += '<tr><td colspan="%d" style="text-align:right;padding:5px 6px;border:1px solid #000;font-weight:bold;">Total Amount INR</td><td style="text-align:center;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td></tr>' % (col - 1, _indian_format(original_amount))
        if overall_disc_pct:
            totals_rows += '<tr><td colspan="%d" style="text-align:right;padding:5px 6px;border:1px solid #000;font-weight:bold;">Discount @ %s%%</td><td style="text-align:center;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td></tr>' % (col - 1, int(overall_disc_pct) if overall_disc_pct == int(overall_disc_pct) else overall_disc_pct, _indian_format(overall_disc_amt))
        elif line_disc_amt > 0.01:
            totals_rows += '<tr><td colspan="%d" style="text-align:right;padding:5px 6px;border:1px solid #000;font-weight:bold;">Discount Amount</td><td style="text-align:center;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td></tr>' % (col - 1, _indian_format(line_disc_amt))
        if flat_disc:
            totals_rows += '<tr><td colspan="%d" style="text-align:right;padding:5px 6px;border:1px solid #000;font-weight:bold;">Discount</td><td style="text-align:center;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td></tr>' % (col - 1, _indian_format(flat_disc))
        if gst_on and tax_rates:
            totals_rows += '<tr><td colspan="%d" style="text-align:right;padding:5px 6px;border:1px solid #000;font-weight:bold;">GST (%s%%)</td><td style="text-align:center;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td></tr>' % (col - 1, int(total_tax_rate), _indian_format(gst_amt))
        final_label = 'Final Discounted Amount' if has_any_disc else 'Total Amount INR'
        totals_rows += '<tr><td colspan="%d" style="text-align:right;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td><td style="text-align:center;padding:5px 6px;border:1px solid #000;font-weight:bold;">%s</td></tr>' % (col - 1, final_label, _indian_format(grand_total))

        table_html = (
            '<div style="' + ('page-break-before:always' if (bool(re.sub(r'<[^>]+>', '', str(self.technical_specs_html or '')).strip()) or bool(self.quote_image_ids)) else 'margin-top:20px') + ';font-family:Calibri,sans-serif;">'
            '<p style="text-align:center;font-size:14px;font-weight:bold;margin:12px 0 10px 0;color:#2F5597;">Quotation</p>'
            '<table style="width:100%%;border-collapse:collapse;font-size:11px;table-layout:fixed;border:1px solid #000;">'
            '%s'
            '<thead><tr>%s</tr></thead>'
            '<tbody>%s</tbody>'
            '</table>'
            '<div style="display:none;">%s</div>'
            '</div>'
        )
        table_html = table_html % (colgroup_html, th_html, rows + totals_rows, totals_html)

        # ── TERMS ──
        terms_html = ''
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            note_content = '<ol>%s</ol>' % items
        elif order.note:
            note_content = str(order.note)
        else:
            note_content = ''
        if note_content:
            terms_html = (
                '<div style="' + ('page-break-before:always;padding-top:20px;' if not (bool(re.sub(r'<[^>]+>', '', str(self.technical_specs_html or '')).strip()) or bool(self.quote_image_ids)) else 'margin-top:30px;') + 'font-family:Calibri,sans-serif;font-size:11px;">'
                '<p style="text-align:center;font-weight:bold;font-size:11px;'
                'padding-bottom:6px;margin-bottom:10px;">'
                'Terms &amp; Conditions</p>'
                + note_content
                + '</div>'
            )

        # ── COMBINE ──
        # Closing signature with Regards
        user = order.user_id
        user_name = user.name or ''
        user_job = user.function if hasattr(user, 'function') else ''
        user_phone = user.partner_id.phone or ''
        user_email = user.partner_id.email or user.email or ''
        company_name = order.company_id.name or ''
        closing_html = '<div style="margin-top:30px;font-family:Calibri,sans-serif;font-size:11px;">'
        closing_html += '<p style="margin:4px 0;">We trust the above offer meets your requirements. Should you require any further clarification or assistance, please do not hesitate to contact us. We look forward to a long and mutually beneficial association.</p>'
        closing_html += '<p style="margin:12px 0 4px 0;">Thanking you and assuring you of our best services at all times.</p>'
        closing_html += '<p style="margin:12px 0 4px 0;"><b>Regards,</b></p>'
        if self.signature_photo:
            sig_b64 = self.signature_photo if isinstance(self.signature_photo, str) else self.signature_photo.decode()
            closing_html += '<img src="data:image/jpeg;base64,%s" style="max-width:350px;max-height:180px;display:block;margin-bottom:8px;"/>' % sig_b64
        closing_html += '</div>'

        annexure_html = ''
        if annexure_tables_pdf:
            annexure_html = '<div style="page-break-before:always;padding-top:10px;font-family:Calibri,sans-serif;">'
            for t_idx, (t_name, t_html) in enumerate(annexure_tables_pdf, 1):
                annexure_html += (
                    '<p style="font-weight:bold;font-size:12px;margin:14px 0 6px 0;color:#0F172A;">%d. %s</p>%s'
                    % (t_idx, t_name, t_html)
                )
            annexure_html += '</div>'

        css_reset = '<style>a{text-decoration:none!important;color:inherit!important;color:#000!important;}a:link,a:visited,a:hover{text-decoration:none!important;border-bottom:none!important;}header,.header,div.header{border:none!important;border-top:none!important;border-bottom:none!important;box-shadow:none!important;}</style>'
        full_html = css_reset + intro_html + img_html + tech_html + table_html + annexure_html + terms_html + closing_html
        self.sudo().write({'document_html': Markup(full_html)})
        import logging
        logging.getLogger(__name__).warning("REBUILD OK - len:%s has_quotation:%s", len(full_html), 'QUOTATION' in full_html)

    def action_apply_terms(self):
        self.ensure_one()
        order = self.order_id
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            order.sudo().write({'note': '<ol>%s</ol>' % items})
        self._rebuild_document_html()
        return True

    def action_apply_terms_and_close(self):
        self.action_apply_terms()
        return {'type': 'ir.actions.act_window_close'}

    def action_save_and_close(self):
        self.ensure_one()
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            self.order_id.sudo().write({'note': '<ol>%s</ol>' % items})
        return {'type': 'ir.actions.act_window_close'}

    def action_add_images(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Quote Images',
            'res_model': 'sale.quote.preview.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('custom_crm_extended.view_quote_images_form').id,
            'target': 'new',
        }

    def _generate_docx_bytes(self):
        self.ensure_one()
        # Save selected terms to order note
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            self.order_id.sudo().write({'note': '<ol>%s</ol>' % items})

        import io, base64
        from docx import Document
        from docx.shared import Pt, RGBColor, Inches
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml.ns import qn
        from odoo.tools import html2plaintext

        doc = Document()
        # Set default font Calibri 11 for entire document
        from docx.oxml.ns import qn as _qn_font
        style = doc.styles['Normal']
        style.font.name = 'Calibri'
        style.font.size = Pt(11)
        style.element.rPr.rFonts.set(_qn_font('w:eastAsia'), 'Calibri')
        for s in doc.styles:
            try:
                s.font.name = 'Calibri'
                s.font.size = Pt(11)
            except:
                pass

        # Page margins
        from docx.oxml import OxmlElement
        section = doc.sections[0]
        section.header_distance = Inches(0.35)
        section.top_margin = Inches(1.1)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

        order = self.order_id
        gst_on = order.x_gst_included

        # ── Word header repeats on every page (Page 1 and all subsequent pages) ──
        from docx.oxml import OxmlElement as _OE
        from docx.oxml.ns import qn as _qn
        section0 = doc.sections[0]
        section0.different_first_page_header_footer = False

        # Explicitly remove titlePg XML element if present so Word treats Page 1 identical to subsequent pages
        sectPr = section0._sectPr
        for titlePg in sectPr.findall(_qn('w:titlePg')):
            sectPr.remove(titlePg)

        # Set logo in both normal header and first_page_header for 100% compatibility across all MS Word versions
        logo_data = order.company_id.logo
        if logo_data:
            if isinstance(logo_data, str):
                logo_data = logo_data.encode()
            logo_raw = base64.b64decode(logo_data)

            for h in [section0.header, section0.first_page_header]:
                try:
                    h.is_linked_to_previous = False
                    for p in h.paragraphs:
                        p.clear()
                    hp = h.paragraphs[0] if h.paragraphs else h.add_paragraph()
                    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    hp.add_run().add_picture(io.BytesIO(logo_raw), width=Inches(2.5))
                except Exception:
                    pass

        # ── Word footer: Page number formatted as "Page X of Y" (1/n) ──
        for f in [section0.footer, section0.first_page_footer]:
            try:
                f.is_linked_to_previous = False
                for p in f.paragraphs:
                    p.clear()
                fp = f.paragraphs[0] if f.paragraphs else f.add_paragraph()
                fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT

                def _add_field_run(p, fld_name):
                    run = p.add_run()
                    r_elem = run._r
                    fld1 = _OE('w:fldChar')
                    fld1.set(_qn('w:fldCharType'), 'begin')
                    instr = _OE('w:instrText')
                    instr.set(_qn('xml:space'), 'preserve')
                    instr.text = fld_name
                    fld2 = _OE('w:fldChar')
                    fld2.set(_qn('w:fldCharType'), 'separate')
                    fld3 = _OE('w:fldChar')
                    fld3.set(_qn('w:fldCharType'), 'end')
                    r_elem.append(fld1)
                    r_elem.append(instr)
                    r_elem.append(fld2)
                    r_elem.append(fld3)
                    run.font.name = 'Calibri'
                    run.font.size = Pt(10)
                    run.font.color.rgb = RGBColor(0, 0, 0)

                _add_field_run(fp, 'PAGE')
                r_slash = fp.add_run('/')
                r_slash.font.name = 'Calibri'
                r_slash.font.size = Pt(10)
                r_slash.font.color.rgb = RGBColor(0, 0, 0)
                _add_field_run(fp, 'NUMPAGES')
            except Exception:
                pass



        # Quotation No and Date - shaded box like PDF

        # Quotation No and Date before To block
        qd_table = doc.add_table(rows=1, cols=2)
        qd_table.style = 'Table Grid'
        from docx.oxml import OxmlElement as _OE4
        from docx.oxml.ns import qn as _qn4
        tbl_pr2 = qd_table._tbl.tblPr
        tbl_borders2 = _OE4('w:tblBorders')
        for bn2 in ['top','left','bottom','right','insideH','insideV']:
            b2 = _OE4('w:%s' % bn2)
            b2.set(_qn4('w:val'), 'none')
            tbl_borders2.append(b2)
        tbl_pr2.append(tbl_borders2)
        ql = qd_table.rows[0].cells[0].paragraphs[0]
        ql.alignment = WD_ALIGN_PARAGRAPH.LEFT
        qlr = ql.add_run('Quotation No: %s' % (self.quote_name or order.name or ''))
        qlr.bold = True
        qlr.font.size = Pt(11)
        qr = qd_table.rows[0].cells[1].paragraphs[0]
        qr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _date = self.quote_date or (order.date_order.date() if order.date_order else fields.Date.today())
        _date_str = _date.strftime('%d/%m/%Y')
        qrr = qr.add_run('Date: %s' % _date_str)
        qrr.font.size = Pt(11)
        qrr.bold = True
        doc.add_paragraph('')

        # To block
        to_para = doc.add_paragraph()
        to_para.add_run('To,').bold = True

        # Contact person first (if available)
        if self.contact_person:
            cp_para = doc.add_paragraph()
            cp_para.add_run(self.contact_person)

        # Company name bold - strip HTML
        import re as _re
        clean_buyer = _re.sub(r'<[^>]+>', '', self.buyer_name or '').strip()
        company_para = doc.add_paragraph()
        company_run = company_para.add_run(clean_buyer)
        company_run.bold = True
        company_run.font.size = Pt(11)



        # Full address with GST
        p = order.partner_id
        # Street
        if p.street:
            doc.add_paragraph(p.street + (', ' + p.street2 if p.street2 else ''))
        elif p.street2:
            doc.add_paragraph(p.street2)
        # City, Zip, State, Country in one line
        loc_parts = [x for x in [
            ('%s %s' % (p.city or '', p.zip or '')).strip(),
            p.state_id.name if p.state_id else '',
            p.country_id.name if p.country_id else '',
        ] if x]
        if loc_parts:
            doc.add_paragraph(', '.join(loc_parts))
        # GST bold


        # Blank line after GST
        doc.add_paragraph('')
        # Email and Phone (prioritize Contact Person -> Lead -> Company)
        cp = order.x_contact_person_id
        lead = order.opportunity_id
        eff_email = (
            cp.email if cp else ''
        ) or (
            lead.email_from if lead else ''
        ) or p.email or ''

        eff_phone = (
            (getattr(cp, 'mobile', '') or getattr(cp, 'phone', '')) if cp else ''
        ) or (
            (getattr(lead, 'x_mobile', '') or getattr(lead, 'phone', '')) if lead else ''
        ) or getattr(p, 'phone', '') or getattr(p, 'mobile', '') or ''

        if eff_email:
            doc.add_paragraph('Email: %s' % eff_email)
        if eff_phone:
            doc.add_paragraph('Ph: %s' % eff_phone)
        # Subject
        subj_para = doc.add_paragraph()
        subj_para.add_run('Subject: ').bold = True
        subj_para.add_run(self.subject or 'Quotation for Products / Services')
        doc.add_paragraph('')
        doc.add_paragraph('Dear Sir,')
        best_offer = self.best_offer_for or ''
        doc.add_paragraph('With reference to your discussion with the undersigned as regards your subject requirement, we are pleased to quote our best offer for %s.' % best_offer)
        doc.add_paragraph('')

        # Images - Page 3
        if self.quote_image_ids:
            # Product Images heading removed
            imgs_list = [att for att in self.quote_image_ids if att.datas]
            # 2-column grid using table
            for i in range(0, len(imgs_list), 2):
                row_atts = imgs_list[i:i+2]
                img_table = doc.add_table(rows=1, cols=2)
                for j, att in enumerate(row_atts):
                    try:
                        img_buf = io.BytesIO(base64.b64decode(att.datas))
                        cell_para = img_table.rows[0].cells[j].paragraphs[0]
                        cell_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        cell_para.add_run().add_picture(img_buf, width=Inches(3))
                    except Exception:
                        pass
                doc.add_paragraph('')

        # Technical Specs - New Page
        if self.technical_specs_html:
            doc.add_page_break()
            ts_heading = doc.add_paragraph()
            ts_run = ts_heading.add_run('Technical Specifications')
            ts_run.bold = True
            ts_run.font.size = Pt(11)
            # Parse HTML and render BOTH text and tables in order
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(str(self.technical_specs_html), 'html.parser')
                # Process all top-level elements in order
                for element in soup.children:
                    if hasattr(element, 'name') and element.name == 'table':
                        # Render table
                        rows = element.find_all('tr')
                        if not rows:
                            continue
                        max_cols = max(len(r.find_all(['td','th'])) for r in rows)
                        if max_cols == 0:
                            continue
                        docx_table = doc.add_table(rows=0, cols=max_cols)
                        docx_table.style = 'Table Grid'
                        for row in rows:
                            cells = row.find_all(['td', 'th'])
                            row_cells = docx_table.add_row().cells
                            for i, cell in enumerate(cells):
                                if i < max_cols:
                                    row_cells[i].text = cell.get_text(strip=True)
                                    if cell.name == 'th':
                                        for para in row_cells[i].paragraphs:
                                            for run in para.runs:
                                                run.bold = True
                                        tc = row_cells[i]._tc
                                        tcPr = tc.get_or_add_tcPr()
                                        shd = OxmlElement('w:shd')
                                        shd.set(qn('w:fill'), 'F0F0F0')
                                        shd.set(qn('w:color'), 'auto')
                                        shd.set(qn('w:val'), 'clear')
                                        tcPr.append(shd)
                        doc.add_paragraph('')
                    elif hasattr(element, 'name') and element.name in ['p', 'div']:
                        # Check if contains nested table
                        nested_tables = element.find_all('table')
                        if nested_tables:
                            # Render any text before table
                            pre_text = element.get_text(separator='\n').strip()
                            for nested_table in nested_tables:
                                pre_text = pre_text.replace(nested_table.get_text(separator='\n'), '').strip()
                            if pre_text:
                                doc.add_paragraph(pre_text)
                            # Render nested tables
                            for nested_table in nested_tables:
                                rows = nested_table.find_all('tr')
                                if not rows:
                                    continue
                                max_cols = max(len(r.find_all(['td','th'])) for r in rows)
                                if max_cols == 0:
                                    continue
                                docx_table = doc.add_table(rows=0, cols=max_cols)
                                docx_table.style = 'Table Grid'
                                for row in rows:
                                    cells = row.find_all(['td', 'th'])
                                    row_cells = docx_table.add_row().cells
                                    for i, cell in enumerate(cells):
                                        if i < max_cols:
                                            row_cells[i].text = cell.get_text(strip=True)
                                            for para in row_cells[i].paragraphs:
                                                for run in para.runs:
                                                    run.font.size = Pt(11)
                                            if cell.name == 'th':
                                                for para in row_cells[i].paragraphs:
                                                    for run in para.runs:
                                                        run.bold = True
                                                        run.font.size = Pt(11)
                                                tc = row_cells[i]._tc
                                                tcPr = tc.get_or_add_tcPr()
                                                shd = OxmlElement('w:shd')
                                                shd.set(qn('w:fill'), 'F0F0F0')
                                                shd.set(qn('w:color'), 'auto')
                                                shd.set(qn('w:val'), 'clear')
                                                tcPr.append(shd)
                                doc.add_paragraph('')
                        else:
                            # Plain text paragraph
                            text = element.get_text(strip=True)
                            if text:
                                para = doc.add_paragraph(text)
                                if element.name in ['h1','h2','h3','h4']:
                                    para.runs[0].bold = True
                    elif hasattr(element, 'name') and element.name in ['h1','h2','h3','h4']:
                        text = element.get_text(strip=True)
                        if text:
                            p = doc.add_paragraph(text)
                            p.runs[0].bold = True
                    elif hasattr(element, 'name') and element.name and element.get_text(strip=True):
                        text = element.get_text(strip=True)
                        if text:
                            doc.add_paragraph(text)
            except Exception as e:
                import logging
                logging.getLogger(__name__).error('Tech specs render error: %s', e)
                doc.add_paragraph(html2plaintext(self.technical_specs_html))


        # Table - on its own page only if tech specs or images exist
        if self.technical_specs_html or self.quote_image_ids:
            doc.add_page_break()
        quot_heading = doc.add_heading('Quotation', 2)
        quot_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Build note map for DOCX
        docx_note_map = {}
        prev_line_id = None
        for l in order.order_line:
            if l.display_type in ('line_note', 'note', 'line_section', 'section'):
                if prev_line_id:
                    docx_note_map.setdefault(prev_line_id, []).append(l.name or '')
            else:
                prev_line_id = l.id
        order_lines = order.order_line.filtered(lambda l: not l.display_type)
        has_discount = any(l.discount for l in order_lines)
        has_overall_discount = getattr(order, 'x_flat_discount_pct', 0) or 0

        if has_discount:
            headers = ['SR.', 'Item Description', 'HSN', 'Qty', 'Unit Price', 'Disc %', 'Amount']
        else:
            headers = ['SR.', 'Item Description', 'HSN', 'Qty', 'Unit Price', 'Amount']

        from docx.shared import Inches as _Inches
        table = doc.add_table(rows=1, cols=len(headers))
        table.style = 'Table Grid'
        table.autofit = False

        from docx.oxml import OxmlElement as _OEM
        from docx.oxml.ns import qn as _qnm

        # Total printable width = page_width - left_margin - right_margin (default 8.27 - 0.8 - 0.8 = 6.67 in = 9605 dxa)
        try:
            p_width_emu = section.page_width - section.left_margin - section.right_margin
            total_dxa = int(p_width_emu / 635)  # 1 dxa = 635 emu (1 inch = 914400 emu = 1440 dxa)
        except Exception:
            total_dxa = 9605

        if total_dxa <= 0:
            total_dxa = 9605

        # Balanced Column Ratios:
        # With Discount (7 cols):    SR: 6%, Item Desc: 36%, HSN: 14%, Qty: 8%, Unit Price: 12%, Disc %: 10%, Amount: 14%
        # Without Discount (6 cols): SR: 6%, Item Desc: 42%, HSN: 15%, Qty: 8%, Unit Price: 14%, Amount: 15%
        if has_discount:
            col_weights = [0.06, 0.36, 0.14, 0.08, 0.12, 0.10, 0.14]
        else:
            col_weights = [0.06, 0.42, 0.15, 0.08, 0.14, 0.15]

        col_dxa = [int(total_dxa * w) for w in col_weights]
        col_dxa[-1] += total_dxa - sum(col_dxa)
        col_widths = [_Inches(dxa / 1440.0) for dxa in col_dxa]

        for i, w in enumerate(col_widths):
            table.columns[i].width = w

        tblPr = table._tbl.tblPr

        # Remove any existing tblW, tblLayout, tblGrid
        for el in tblPr.findall(_qnm('w:tblW')):
            tblPr.remove(el)
        for el in tblPr.findall(_qnm('w:tblLayout')):
            tblPr.remove(el)
        for el in table._tbl.findall(_qnm('w:tblGrid')):
            table._tbl.remove(el)

        # 1. Force fixed table layout so LibreOffice strictly respects column widths
        tblLayout = _OEM('w:tblLayout')
        tblLayout.set(_qnm('w:type'), 'fixed')
        tblPr.append(tblLayout)

        # 2. Set table width to auto so LibreOffice does NOT dump excess width into the last column
        tblW = _OEM('w:tblW')
        tblW.set(_qnm('w:w'), '0')
        tblW.set(_qnm('w:type'), 'auto')
        tblPr.append(tblW)

        # 3. Add explicit w:tblGrid immediately after tblPr (mandatory OpenXML order for LibreOffice)
        tblGrid = _OEM('w:tblGrid')
        for dxa in col_dxa:
            gridCol = _OEM('w:gridCol')
            gridCol.set(_qnm('w:w'), str(dxa))
            tblGrid.append(gridCol)
        tblPr.addnext(tblGrid)

        # Helper to set cell width, compact margins, and optional noWrap
        def format_cell(cell, dxa_w, inch_w, top=40, bottom=40, left=40, right=40, nowrap=False):
            cell.width = inch_w
            tcPr = cell._tc.get_or_add_tcPr()
            # Set explicit tcW
            for existing_w in tcPr.findall(_qnm('w:tcW')):
                tcPr.remove(existing_w)
            tcW = _OEM('w:tcW')
            tcW.set(_qnm('w:w'), str(dxa_w))
            tcW.set(_qnm('w:type'), 'dxa')
            tcPr.append(tcW)
            # Set margins
            for existing_mar in tcPr.findall(_qnm('w:tcMar')):
                tcPr.remove(existing_mar)
            tcMar = _OEM('w:tcMar')
            for side, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
                m = _OEM('w:%s' % side)
                m.set(_qnm('w:w'), str(val))
                m.set(_qnm('w:type'), 'dxa')
                tcMar.append(m)
            tcPr.append(tcMar)
            # Prevent text wrapping on columns like Qty, Unit Price, HSN, Disc %, SR.
            if nowrap:
                if not tcPr.findall(_qnm('w:noWrap')):
                    tcPr.append(_OEM('w:noWrap'))

        hdr_cells = table.rows[0].cells
        for i, h in enumerate(headers):
            cell = hdr_cells[i]
            p = cell.paragraphs[0]
            p.text = ''
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            run = p.add_run(h)
            run.bold = True
            run.font.name = 'Calibri'
            run.font.size = Pt(10)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            tcPr = cell._tc.get_or_add_tcPr()
            shd = OxmlElement('w:shd')
            shd.set(qn('w:fill'), 'D9E1F2')
            shd.set(qn('w:color'), 'auto')
            shd.set(qn('w:val'), 'clear')
            tcPr.append(shd)
            # Do not wrap any header cells
            format_cell(cell, col_dxa[i], col_widths[i], top=60, bottom=60, left=20, right=20, nowrap=True)

        # Repeat table header on subsequent pages when table splits across pages
        header_trPr = table.rows[0]._tr.get_or_add_trPr()
        header_trPr.append(OxmlElement('w:tblHeader'))
        header_trPr.append(OxmlElement('w:cantSplit'))

        annexure_tables_docx = []
        for idx, line in enumerate(order_lines, 1):
            row = table.add_row()
            row_trPr = row._tr.get_or_add_trPr()
            row_trPr.append(OxmlElement('w:cantSplit'))
            row_cells = row.cells
            desc = line.x_product_name or line.product_id.product_tmpl_id.with_context(lang='en_US').name or ''
            part_no = line.x_product_code or line.product_id.default_code or ''
            if part_no:
                desc += '\nPart No: ' + part_no
            extra_name_lines_d = [l.strip() for l in (line.name or '').split('\n')[1:] if l.strip()]
            if extra_name_lines_d:
                desc += '\nDescription: ' + '\n'.join(extra_name_lines_d)
            if line.x_make:
                desc += '\nMake: ' + line.x_make
            docx_notes_list = docx_note_map.get(line.id, [])
            docx_table_html = ''
            clean_docx_notes = []
            for n in docx_notes_list:
                n_str = str(n or '')
                if '<table' in n_str and '</table>' in n_str:
                    import re as _re_tbl
                    t_match = _re_tbl.search(r'<table[^>]*>.*?</table>', n_str, flags=_re_tbl.IGNORECASE | _re_tbl.DOTALL)
                    if t_match:
                        docx_table_html = t_match.group(0)
                        n_rest = n_str.replace(docx_table_html, '').strip()
                        if n_rest:
                            clean_docx_notes.append(n_rest)
                    else:
                        clean_docx_notes.append(n_str)
                else:
                    clean_docx_notes.append(n_str)

            if clean_docx_notes:
                desc += '\nDescription:'
                for n in clean_docx_notes:
                    desc += '\n' + n
            hsn = line.product_id.l10n_in_hsn_code or ''
            unit_price = line.price_unit or 0
            disc_pct = line.discount or 0
            qty = int(line.product_uom_qty or 0)
            amount = line.price_subtotal or 0

            if has_discount:
                disc_str = '(%s%%)' % int(disc_pct) if disc_pct else '-'
                row_data = [str(idx), desc, hsn, str(qty), _indian_format(unit_price), disc_str, _indian_format(amount)]
            else:
                row_data = [str(idx), desc, hsn, str(qty), _indian_format(unit_price), _indian_format(amount)]

            for i, val in enumerate(row_data):
                cell = row_cells[i]
                if i == 1:
                    # Item description with bold labels
                    cell.paragraphs[0].clear()
                    parts = val.split('\n')
                    for pi, part in enumerate(parts):
                        if pi == 0:
                            p = cell.paragraphs[0]
                        else:
                            p = cell.add_paragraph()
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        if part.startswith('[NOTE]') and '[/NOTE]' in part:
                            note_text = part.replace('[NOTE]', '').replace('[/NOTE]', '')
                            r1 = p.add_run('Description:')
                            r1.bold = True
                            r1.font.size = Pt(10)
                            r2 = p.add_run(' ' + note_text)
                            r2.italic = True
                            r2.font.size = Pt(10)
                        elif part.startswith('Make:') or part.startswith('Description:') or part.startswith('Part No:'):
                            label, _, rest = part.partition(':')
                            r1 = p.add_run(label + ':')
                            r1.bold = True
                            r1.font.size = Pt(10)
                            r2 = p.add_run(rest)
                            r2.font.size = Pt(10)
                        else:
                            r = p.add_run(part)
                            r.font.size = Pt(10)
                            line_bin = line.with_context(bin_size=False)
                    prod_bin = line.product_id.with_context(bin_size=False) if line.product_id else False
                    tmpl_bin = line.product_id.product_tmpl_id.with_context(bin_size=False) if (line.product_id and line.product_id.product_tmpl_id) else False
                    main_img = (
                        line_bin.x_product_image
                        or (prod_bin and (prod_bin.image_128 or prod_bin.image_1920))
                        or (tmpl_bin and (tmpl_bin.image_128 or tmpl_bin.image_1920))
                    )
                    all_imgs = [main_img] if main_img else []
                    raw_desc = (tmpl_bin.description if tmpl_bin else '') or (prod_bin.description if prod_bin else '') or ''
                    if raw_desc:
                        import re as _re_img
                        seen_ids = set()
                        for m_id in _re_img.findall(r'(?:data-attachment-id="|/web/image/)(\d+)', str(raw_desc)):
                            aid = int(m_id)
                            if aid in seen_ids:
                                continue
                            seen_ids.add(aid)
                            att = self.env['ir.attachment'].sudo().browse(aid).with_context(bin_size=False)
                            if att.exists() and att.datas:
                                all_imgs.append(att.datas)
                    if all_imgs:
                        p_img = cell.add_paragraph()
                        p_img.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        p_img.paragraph_format.space_before = Pt(4)
                        p_img.paragraph_format.space_after = Pt(0)
                        for im_b64 in all_imgs:
                            try:
                                from PIL import Image as _PILImage
                                img_bytes = base64.b64decode(im_b64)
                                is_svg = img_bytes.lstrip().startswith((b'<svg', b'<?xml'))
                                is_webp = len(img_bytes) >= 12 and img_bytes[:4] == b'RIFF' and img_bytes[8:12] == b'WEBP'
                                if is_svg or is_webp:
                                    import subprocess, tempfile, os
                                    ext = '.svg' if is_svg else '.webp'
                                    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                                        tf.write(img_bytes)
                                        src_path = tf.name
                                    png_path = src_path + '.png'
                                    converted = False
                                    cmds = (
                                        [['rsvg-convert', '-o', png_path, src_path], ['convert', src_path, png_path]]
                                        if is_svg
                                        else [['dwebp', src_path, '-o', png_path], ['convert', src_path, png_path], ['ffmpeg', '-y', '-i', src_path, png_path]]
                                    )
                                    for cmd in cmds:
                                        try:
                                            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                                            converted = True
                                            break
                                        except Exception:
                                            continue
                                    if converted and os.path.exists(png_path):
                                        with open(png_path, 'rb') as pf:
                                            png_buf = io.BytesIO(pf.read())
                                    else:
                                        pil_img = _PILImage.open(io.BytesIO(img_bytes))
                                        png_buf = io.BytesIO()
                                        pil_img.save(png_buf, format='PNG')
                                        png_buf.seek(0)
                                    for p_tmp in (src_path, png_path):
                                        if os.path.exists(p_tmp):
                                            os.unlink(p_tmp)
                                else:
                                    pil_img = _PILImage.open(io.BytesIO(img_bytes))
                                    png_buf = io.BytesIO()
                                    pil_img.save(png_buf, format='PNG')
                                    png_buf.seek(0)
                                p_img.add_run().add_picture(png_buf, width=_Inches(0.77))
                                p_img.add_run(' ')
                            except Exception as img_err:
                                import logging
                                logging.getLogger(__name__).warning("DOCX product image embed failed (%s): head=%r", img_err, im_b64[:40])
                    format_cell(cell, col_dxa[i], col_widths[i], top=40, bottom=40, left=40, right=40, nowrap=False)
                else:
                    p = cell.paragraphs[0]
                    p.text = ''
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    p.paragraph_format.line_spacing = 1.0
                    r = p.add_run(val)
                    r.font.name = 'Calibri'
                    r.font.size = Pt(10)
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    # Apply width and nowrap to numeric/code columns (all except description)
                    format_cell(cell, col_dxa[i], col_widths[i], top=40, bottom=40, left=20, right=20, nowrap=True)

            if not docx_table_html and raw_desc and ('<table' in raw_desc and '</table>' in raw_desc):
                import re as _re_tbl
                t_match = _re_tbl.search(r'<table[^>]*>.*?</table>', raw_desc, flags=_re_tbl.IGNORECASE | _re_tbl.DOTALL)
                if t_match:
                    docx_table_html = t_match.group(0)

            if docx_table_html:
                prod_title_d = line.x_product_name or line.product_id.product_tmpl_id.with_context(lang='en_US').name or 'Product'
                annexure_tables_docx.append((prod_title_d, docx_table_html))

        # Totals below table - clean dedicated right-aligned table so main table grid is never distorted
        untaxed = order.amount_untaxed
        overall_disc_pct_d = getattr(order, 'x_flat_discount_pct', 0) or 0
        flat_disc_d = getattr(order, 'x_flat_discount', 0) or 0
        overall_disc_amt_d = untaxed * overall_disc_pct_d / 100 if overall_disc_pct_d else 0
        net_d = max(0.0, untaxed - overall_disc_amt_d - flat_disc_d)
        tax_rates_d = set()
        for line in order.order_line.filtered(lambda x: not x.display_type):
            for tax in line.tax_ids:
                tax_rates_d.add(float(tax.amount))
        total_tax_rate_d = sum(tax_rates_d)
        gst_on_d = self.x_gst_included
        # Calculate GST matching the Sales Order page (order.amount_tax or standard tax on subtotal)
        gst_amt_d = float(order.amount_tax) if (gst_on_d and order.amount_tax) else (untaxed * total_tax_rate_d / 100 if (gst_on_d and tax_rates_d) else 0.0)
        grand_total_d = net_d + gst_amt_d if gst_on_d else net_d

        def _add_total_row(label, value):
            ncols = len(headers)
            row = table.add_row()
            row_trPr = row._tr.get_or_add_trPr()
            row_trPr.append(OxmlElement('w:cantSplit'))
            row_cells = row.cells

            # Use OpenXML horizontal merge (w:hMerge) across cells 0 to ncols - 2.
            # This keeps all columns in the row so LibreOffice NEVER distorts the table grid!
            for col_idx in range(ncols - 1):
                cell = row_cells[col_idx]
                format_cell(cell, col_dxa[col_idx], col_widths[col_idx], top=40, bottom=40, left=40, right=40, nowrap=True)
                tcPr = cell._tc.get_or_add_tcPr()
                for existing_hm in tcPr.findall(_qnm('w:hMerge')):
                    tcPr.remove(existing_hm)
                hMerge = _OEM('w:hMerge')
                hMerge.set(_qnm('w:val'), 'restart' if col_idx == 0 else 'continue')
                tcPr.append(hMerge)

                p = cell.paragraphs[0]
                p.text = ''
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                if col_idx == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    mr = p.add_run(label)
                    mr.bold = True
                    mr.font.name = 'Calibri'
                    mr.font.size = Pt(11)

            # Value cell in the last column
            val_cell = row_cells[ncols - 1]
            format_cell(val_cell, col_dxa[-1], col_widths[-1], top=40, bottom=40, left=20, right=20, nowrap=True)
            vp = val_cell.paragraphs[0]
            vp.text = ''
            vp.paragraph_format.space_before = Pt(0)
            vp.paragraph_format.space_after = Pt(0)
            vp.paragraph_format.line_spacing = 1.0
            vp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            vr = vp.add_run(str(value))
            vr.bold = True
            vr.font.name = 'Calibri'
            vr.font.size = Pt(11)

        original_amount_d = sum(l.price_unit * l.product_uom_qty for l in order.order_line.filtered(lambda x: not x.display_type))
        line_disc_amt_d = original_amount_d - untaxed
        has_any_disc_d = (line_disc_amt_d > 0.01) or bool(overall_disc_pct_d) or bool(flat_disc_d)

        if has_any_disc_d:
            _add_total_row('Total Amount INR', _indian_format(original_amount_d))
        if overall_disc_pct_d:
            _add_total_row('Discount @ %s%%' % (int(overall_disc_pct_d) if overall_disc_pct_d == int(overall_disc_pct_d) else overall_disc_pct_d), _indian_format(overall_disc_amt_d))
        elif line_disc_amt_d > 0.01:
            _add_total_row('Discount Amount', _indian_format(line_disc_amt_d))
        if flat_disc_d:
            _add_total_row('Discount', _indian_format(flat_disc_d))
        if gst_on_d and tax_rates_d:
            _add_total_row('GST (%s%%)' % int(total_tax_rate_d), _indian_format(gst_amt_d))
        final_label_d = 'Final Discounted Amount' if has_any_disc_d else 'Total Amount INR'
        _add_total_row(final_label_d, _indian_format(grand_total_d))

        # ── Product Internal Note Tables (right after quotation table, starting on a new page, before Terms & Conditions) ──
        if annexure_tables_docx:
            from docx.oxml import OxmlElement as _OEM_a
            from docx.oxml.ns import qn as _qnm_a
            from docx.shared import Inches as _Inches_a
            full_dxa = sum(col_dxa)
            for t_idx, (t_name, t_html) in enumerate(annexure_tables_docx, 1):
                p_hdr = doc.add_paragraph()
                if t_idx == 1:
                    p_hdr.paragraph_format.page_break_before = True
                p_hdr.paragraph_format.space_before = Pt(10 if t_idx > 1 else 0)
                p_hdr.paragraph_format.space_after = Pt(4)
                r_hdr = p_hdr.add_run(f"{t_idx}. {t_name}")
                r_hdr.bold = True
                r_hdr.font.name = 'Calibri'
                r_hdr.font.size = Pt(11)
                try:
                    from bs4 import BeautifulSoup
                    soup_t = BeautifulSoup(t_html, 'html.parser')
                    tbl_tag = soup_t.find('table')
                    if tbl_tag:
                        tr_tags = tbl_tag.find_all('tr')
                        if tr_tags:
                            n_cols = max(len(tr.find_all(['td', 'th'])) for tr in tr_tags)
                            if n_cols > 0:
                                spec_t = doc.add_table(rows=len(tr_tags), cols=n_cols)
                                spec_t.style = 'Table Grid'
                                spec_t.autofit = False

                                tblPr = spec_t._tbl.tblPr
                                for existing_w in tblPr.findall(_qnm_a('w:tblW')):
                                    tblPr.remove(existing_w)
                                tblW = _OEM_a('w:tblW')
                                tblW.set(_qnm_a('w:w'), str(full_dxa))
                                tblW.set(_qnm_a('w:type'), 'dxa')
                                tblPr.append(tblW)

                                if n_cols == 2:
                                    w0 = int(full_dxa * 0.30)
                                    col_widths_dxa = [w0, full_dxa - w0]
                                else:
                                    eq_w = full_dxa // n_cols
                                    col_widths_dxa = [eq_w] * n_cols

                                tblGrid = spec_t._tbl.tblGrid
                                for existing_gc in tblGrid.findall(_qnm_a('w:gridCol')):
                                    tblGrid.remove(existing_gc)
                                for c_w in col_widths_dxa:
                                    gc = _OEM_a('w:gridCol')
                                    gc.set(_qnm_a('w:w'), str(c_w))
                                    tblGrid.append(gc)

                                for r_i, tr_el in enumerate(tr_tags):
                                    s_row = spec_t.rows[r_i]
                                    s_row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
                                    cell_els = tr_el.find_all(['td', 'th'])
                                    for c_i, c_el in enumerate(cell_els):
                                        if c_i < n_cols:
                                            w_c = s_row.cells[c_i]
                                            c_w = col_widths_dxa[c_i]
                                            format_cell(w_c, c_w, _Inches_a(c_w / 1440.0), top=25, bottom=25, left=40, right=40, nowrap=False)
                                            if c_el.name == 'th' or (n_cols == 2 and c_i == 0):
                                                shd = _OEM_a('w:shd')
                                                shd.set(_qnm_a('w:val'), 'clear')
                                                shd.set(_qnm_a('w:color'), 'auto')
                                                shd.set(_qnm_a('w:fill'), 'F8FAFC')
                                                w_c._tc.get_or_add_tcPr().append(shd)
                                            p_w = w_c.paragraphs[0]
                                            p_w.text = ''
                                            p_w.paragraph_format.space_before = Pt(1)
                                            p_w.paragraph_format.space_after = Pt(1)
                                            p_w.paragraph_format.line_spacing = 1.0
                                            run_w = p_w.add_run(c_el.get_text().strip())
                                            run_w.font.name = 'Calibri'
                                            run_w.font.size = Pt(10)
                                            if c_el.name == 'th' or (n_cols == 2 and c_i == 0) or c_el.find('b') or c_el.find('strong'):
                                                run_w.bold = True
                except Exception as _err_tbl:
                    import logging
                    logging.getLogger(__name__).warning("DOCX annexure table render error: %s", _err_tbl)

        # Terms & Conditions - new page (without blank page)
        if self.selected_term_ids or order.note:
            terms_heading = doc.add_heading('Terms & Conditions', 2)
            terms_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if annexure_tables_docx or not (bool(re.sub(r'<[^>]+>', '', str(self.technical_specs_html or '')).strip()) or bool(self.quote_image_ids)):
                terms_heading.paragraph_format.page_break_before = True
            if self.selected_term_ids:
                order_note = '<ol>' + ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence')) + '</ol>'
            else:
                order_note = str(order.note)
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(order_note, 'html.parser')
                lists = soup.find_all(['ol', 'ul'])
                if lists:
                    for element in soup.children:
                        if hasattr(element, 'name') and element.name in ['ol', 'ul']:
                            for li in element.find_all('li', recursive=False):
                                text = li.get_text(strip=True)
                                if text:
                                    doc.add_paragraph(text, style='List Number' if element.name == 'ol' else 'List Bullet')
                        elif hasattr(element, 'name') and element.name in ['p', 'div']:
                            text = element.get_text(strip=True)
                            if text:
                                doc.add_paragraph(text)
                else:
                    for element in soup.find_all(['p', 'div']):
                        text = element.get_text(strip=True)
                        if text:
                            doc.add_paragraph(text)
                    if not soup.find_all(['p', 'div']):
                        doc.add_paragraph(soup.get_text(strip=True))
            except Exception as e:
                import logging
                logging.getLogger(__name__).error('Terms render error: %s', e)
                doc.add_paragraph(html2plaintext(order.note))



        # ── Closing signature block (matches PDF) ──
        doc.add_paragraph('')
        doc.add_paragraph('We trust the above offer meets your requirements. Should you require any further clarification or assistance, please do not hesitate to contact us. We look forward to a long and mutually beneficial association.')
        doc.add_paragraph('Thanking you and assuring you of our best services at all times.')
        regards_p = doc.add_paragraph()
        regards_run = regards_p.add_run('Regards,')
        regards_run.bold = True
        if self.signature_photo:
            from docx.shared import Inches
            sig_data = self.signature_photo if isinstance(self.signature_photo, bytes) else self.signature_photo.encode() if isinstance(self.signature_photo, str) else self.signature_photo
            sig_bytes = base64.b64decode(sig_data)
            doc.add_picture(io.BytesIO(sig_bytes), width=Inches(3.6))

        # Save
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf.read()

    def action_download_docx(self):
        self.ensure_one()
        import base64
        docx_data = self._generate_docx_bytes()
        attachment = self.env['ir.attachment'].create({
            'name': 'Quotation-%s.docx' % (self.quote_name or 'quote'),
            'type': 'binary',
            'datas': base64.b64encode(docx_data).decode(),
            'res_model': 'sale.quote.preview.wizard',
            'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def action_send_email(self):
        self.ensure_one()
        # Save selected terms to order note
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            self.order_id.sudo().write({'note': '<ol>%s</ol>' % items})

        import base64
        self._rebuild_document_html()
        order = self.order_id
        best_offer = self.best_offer_for or ''
        subject = self.subject or ('Quotation %s - %s' % (self.quote_name or '', order.partner_id.name or ''))
        body = '<p>Dear Sir,</p><p>' + self.env['ir.config_parameter'].sudo().get_param('sale.quote.intro.template', 'With reference to your discussion with the undersigned as regards your subject requirement, we are pleased to quote our best offer for') + '</p><p>Please find the attached quotation for your reference.</p><p>Best Regards,<br/>%s</p>' % (self.seller_name or '')

        # Generate PDF from HTML content directly
        try:
            from odoo.tools import pdf as pdf_tools
            html = self.document_html or ''
            # Use wkhtmltopdf directly
            import subprocess, tempfile, os
            with tempfile.NamedTemporaryFile(suffix='.html', delete=False, mode='w', encoding='utf-8') as f:
                f.write('<html><body>%s</body></html>' % str(html))
                html_file = f.name
            pdf_file = html_file.replace('.html', '.pdf')
            subprocess.run(['wkhtmltopdf', '--quiet', '--no-header-line', '--no-footer-line', '--margin-top', '10', '--margin-bottom', '10', '--margin-left', '10', '--margin-right', '10', html_file, pdf_file], check=True)
            with open(pdf_file, 'rb') as f:
                pdf_content = f.read()
            os.unlink(html_file)
            os.unlink(pdf_file)
            attachment = self.env['ir.attachment'].create({
                'name': 'Quotation-%s.pdf' % (self.quote_name or 'quote'),
                'type': 'binary',
                'datas': base64.b64encode(pdf_content).decode(),
                'res_model': 'sale.order',
                'res_id': order.id,
                'mimetype': 'application/pdf',
            })
            attachment_ids = [(4, attachment.id)]
        except Exception as e:
            import logging
            logging.getLogger(__name__).error('PDF generation failed: %s', e)
            attachment_ids = []

        return {
            'type': 'ir.actions.act_window',
            'name': 'Send Email',
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_model': 'sale.order',
                'default_res_ids': [order.id],
                'default_subject': subject,
                'default_body': body,
                'default_attachment_ids': attachment_ids,
                'default_partner_ids': [(4, order.partner_id.id)] if order.partner_id else [],
            },
        }

    def action_print_edited_pdf(self):
        self.ensure_one()
        import os, tempfile, subprocess, base64, logging, shutil
        _log = logging.getLogger(__name__)

        # Save selected terms to order note
        if self.selected_term_ids:
            items = ''.join('<li>%s</li>' % (t.content or '') for t in self.selected_term_ids.sorted('sequence'))
            self.order_id.sudo().write({'note': '<ol>%s</ol>' % items})

        # Check if libreoffice/soffice is available on the system
        libreoffice_bin = (
            shutil.which('libreoffice') or
            shutil.which('soffice') or
            (os.path.exists('/usr/bin/libreoffice') and '/usr/bin/libreoffice') or
            (os.path.exists('/usr/bin/soffice') and '/usr/bin/soffice') or
            (os.path.exists('/usr/lib/libreoffice/program/soffice') and '/usr/lib/libreoffice/program/soffice')
        )
        _log.info("LibreOffice binary detected: %s", libreoffice_bin)
        if libreoffice_bin:
            try:
                docx_bytes = self._generate_docx_bytes()
                with tempfile.TemporaryDirectory() as tmp_dir:
                    docx_path = os.path.join(tmp_dir, 'quotation.docx')
                    with open(docx_path, 'wb') as f:
                        f.write(docx_bytes)

                    # LibreOffice needs a writable HOME or UserInstallation directory
                    user_profile_dir = os.path.join(tmp_dir, 'lo_profile')
                    os.makedirs(user_profile_dir, exist_ok=True)
                    cmd = [
                        libreoffice_bin,
                        '--headless',
                        '--invisible',
                        '--nocrashreport',
                        '--nodefault',
                        '--nofirststartwizard',
                        '--nolockcheck',
                        '--nologo',
                        '-env:UserInstallation=file://' + os.path.abspath(user_profile_dir).replace('\\', '/'),
                        '--convert-to',
                        'pdf:writer_pdf_Export',
                        docx_path,
                        '--outdir',
                        tmp_dir
                    ]
                    env = dict(os.environ)
                    env['HOME'] = tmp_dir
                    _log.info("Converting quotation DOCX to PDF via LibreOffice: %s", cmd)
                    res = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, env=env)
                    _log.info("LibreOffice exit=%s stdout=%s stderr=%s", res.returncode, res.stdout.decode('utf-8', errors='ignore'), res.stderr.decode('utf-8', errors='ignore'))

                    # LibreOffice outputs with same basename as input: quotation.pdf
                    base_name, _ = os.path.splitext(os.path.basename(docx_path))
                    pdf_path = os.path.join(tmp_dir, base_name + '.pdf')
                    if not os.path.exists(pdf_path):
                        # Search for any .pdf generated in tmp_dir
                        for f in os.listdir(tmp_dir):
                            if f.endswith('.pdf'):
                                pdf_path = os.path.join(tmp_dir, f)
                                break

                    if os.path.exists(pdf_path):
                        with open(pdf_path, 'rb') as f:
                            pdf_data = f.read()

                        pdf_name = 'Quotation-%s.pdf' % (self.quote_name or 'quote')
                        attachment = self.env['ir.attachment'].create({
                            'name': pdf_name,
                            'type': 'binary',
                            'datas': base64.b64encode(pdf_data).decode(),
                            'res_model': 'sale.quote.preview.wizard',
                            'res_id': self.id,
                            'mimetype': 'application/pdf',
                        })
                        return {
                            'type': 'ir.actions.act_url',
                            'url': '/web/content/%s?download=true' % attachment.id,
                            'target': 'self',
                        }
                    else:
                        _log.warning("LibreOffice finished with returncode %s but %s was not found.", res.returncode, pdf_path)
            except Exception as e:
                _log.exception("LibreOffice DOCX-to-PDF conversion failed, falling back to QWeb: %s", e)

        # Fallback to standard QWeb PDF if LibreOffice is not installed
        self._rebuild_document_html()
        return self.env['ir.actions.report'].search([('report_name','=','custom_crm_extended.report_sale_quote_preview_wizard')], limit=1).report_action(self)

