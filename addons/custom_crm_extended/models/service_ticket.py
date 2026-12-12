# -*- coding: utf-8 -*-
import re
from lxml import etree
from odoo import models, fields, api, _
from odoo.osv import expression
from odoo.exceptions import ValidationError, UserError

class ServiceTicketComplaintType(models.Model):
    _name = 'service.ticket.complaint.type'
    _description = 'Service Ticket Complaint Type'
    _order = 'sequence, id'

    name = fields.Char(string='Complaint Type', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)

    def unlink(self):
        for rec in self:
            name_clean = (rec.name or '').strip().lower()
            if name_clean in ('breakdown', 'pm'):
                raise UserError(_(
                    "The Complaint Type '%s' is a core system requirement and cannot be deleted."
                ) % rec.name)

            count = self.env['service.ticket'].search_count([('complaint_type_id', '=', rec.id)])
            if count > 0:
                raise UserError(_(
                    "The Complaint Type '%s' is used in %s Service Ticket(s) and cannot be deleted. You can uncheck 'Active' to archive it."
                ) % (rec.name, count))
        return super().unlink()

    def write(self, vals):
        if 'name' in vals:
            for rec in self:
                name_clean = (rec.name or '').strip().lower()
                new_clean = (vals.get('name') or '').strip().lower()
                if name_clean in ('breakdown', 'pm') and name_clean != new_clean:
                    raise UserError(_(
                        "The Complaint Type '%s' is a core system requirement and cannot be renamed."
                    ) % rec.name)
        if vals.get('active') is False:
            for rec in self:
                name_clean = (rec.name or '').strip().lower()
                if name_clean in ('breakdown', 'pm'):
                    raise UserError(_(
                        "The Complaint Type '%s' is a core system requirement and cannot be deactivated."
                    ) % rec.name)
        return super().write(vals)


class ServiceTicket(models.Model):
    _name = 'service.ticket'
    _description = 'Service Ticket'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'ticket_id'
    _order = 'id desc'

    name = fields.Char(string='Ticket Number', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    ticket_id = fields.Char(string='Ticket ID', required=True, copy=False, tracking=True, readonly=True)
    ticket_datetime = fields.Datetime(string='Ticket Date & Time', default=fields.Datetime.now, required=True, tracking=True, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, tracking=True)

    def init(self):
        super().init()
        # Pure Odoo ORM backfill - zero plain SQL queries
        ComplaintType = self.env['service.ticket.complaint.type'].sudo()
        bd = ComplaintType.search([('name', '=ilike', 'Breakdown')], limit=1)
        pm = ComplaintType.search([('name', '=ilike', 'PM')], limit=1)
        fc = ComplaintType.search([('name', '=ilike', 'Free Call')], limit=1)
        inst = ComplaintType.search([('name', '=ilike', 'Installation')], limit=1)

        Ticket = self.sudo()
        if bd:
            Ticket.search([('complaint_type', '=', 'breakdown'), ('complaint_type_id', '=', False)]).write({'complaint_type_id': bd.id})
        if pm:
            Ticket.search([('complaint_type', '=', 'pm'), ('complaint_type_id', '=', False)]).write({'complaint_type_id': pm.id})
        if fc:
            Ticket.search([('complaint_type', '=', 'free_call'), ('complaint_type_id', '=', False)]).write({'complaint_type_id': fc.id})
        if inst:
            Ticket.search([('complaint_type', '=', 'installation'), ('complaint_type_id', '=', False)]).write({'complaint_type_id': inst.id})

        # Any remaining ticket without complaint_type_id defaults to Breakdown
        if bd:
            Ticket.search([('complaint_type_id', '=', False)]).write({'complaint_type_id': bd.id})

    # Equipment & Customer Linkage
    equipment_id = fields.Many2one('equipment.master', string='Equipment', tracking=True)
    amc_id = fields.Many2one('amc.contract', string='AMC Contract', domain="[('contract_status', '!=', 'draft')]", tracking=True)
    partner_id = fields.Many2one('res.partner', string='Customer Name')
    site_name = fields.Char(string='Site Name')
    contact_person = fields.Char(string='Contact Person')
    contact_number = fields.Char(string='Contact Number')
    email = fields.Char(string='Customer Email')

    allowed_partner_ids = fields.Many2many('res.partner', compute='_compute_allowed_partners_equipments')
    allowed_equipment_ids = fields.Many2many('equipment.master', compute='_compute_allowed_partners_equipments')

    @api.depends('equipment_id', 'partner_id')
    def _compute_allowed_partners_equipments(self):
        for rec in self:
            # 1. Calculate allowed partners for equipment
            if rec.equipment_id and rec.equipment_id.partner_id:
                eq_p = rec.equipment_id.partner_id
                company_p = eq_p.commercial_partner_id or (eq_p.parent_id if eq_p.parent_id else eq_p)
                rec.allowed_partner_ids = eq_p | company_p | eq_p.child_ids
            else:
                rec.allowed_partner_ids = self.env['res.partner'].search([])

            # 2. Calculate allowed equipments for partner
            if rec.partner_id:
                p = rec.partner_id
                comp = p.commercial_partner_id or (p.parent_id if p.parent_id else p)
                partner_set = (p | comp | p.child_ids).ids
                rec.allowed_equipment_ids = self.env['equipment.master'].search([('partner_id', 'in', partner_set)])
            else:
                rec.allowed_equipment_ids = self.env['equipment.master'].search([])
    
    # Equipment Specs (Auto-filled from equipment)
    model_number = fields.Char(string='Model Number')
    serial_number = fields.Char(string='Serial Number')
    part_number = fields.Char(string='Part Number')

    @api.constrains('equipment_id', 'partner_id')
    def _check_equipment_partner_match(self):
        for rec in self:
            if rec.equipment_id and rec.partner_id:
                eq_partner = rec.equipment_id.partner_id
                if eq_partner:
                    valid_partners = rec.partner_id | rec.partner_id.commercial_partner_id | rec.partner_id.child_ids
                    if eq_partner not in valid_partners and rec.partner_id not in (eq_partner | eq_partner.commercial_partner_id | eq_partner.child_ids):
                        raise ValidationError(_(
                            "Equipment '%s' (Serial: %s) belongs to customer '%s', not '%s'. Please select matching customer and equipment."
                        ) % (
                            rec.equipment_id.display_name,
                            rec.equipment_id.serial_number or '-',
                            eq_partner.display_name,
                            rec.partner_id.display_name
                        ))

    @api.onchange('partner_id')
    def _onchange_partner_id_sync_equipment(self):
        if not self.partner_id:
            self.equipment_id = False
            self.model_number = False
            self.serial_number = False
            self.part_number = False
            self.site_name = False
            self.contact_person = False
            self.contact_number = False
            self.email = False
            self.amc_id = False
            return {'domain': {'equipment_id': []}}

        p = self.partner_id
        company_partner = p.commercial_partner_id or (p.parent_id if p.parent_id else p)

        # Basic customer contact info
        if not self.contact_person:
            self.contact_person = p.name
        if not self.contact_number:
            self.contact_number = getattr(p, 'phone', False) or getattr(p, 'mobile', False) or False
        if not self.email:
            self.email = getattr(p, 'email', False) or False
        if not self.site_name:
            self.site_name = getattr(p, 'x_site_name', False) or getattr(company_partner, 'x_site_name', False) or False

        # Find all equipments owned by this partner or its parent/branches
        partner_ids = (p | company_partner | p.child_ids).ids
        equipments = self.env['equipment.master'].search([('partner_id', 'in', partner_ids)])

        if len(equipments) == 1:
            # Single equipment holder: auto-select and auto-fill specs!
            eq = equipments[0]
            self.equipment_id = eq
            self.site_name = eq.site_name or self.site_name
            self.contact_person = eq.contact_person or self.contact_person
            self.contact_number = eq.contact_number or self.contact_number
            self.email = eq.email or self.email
            self.model_number = eq.model_number
            self.serial_number = eq.serial_number
            self.part_number = eq.part_number
        else:
            # Multiple equipments or none: if current equipment doesn't belong to this partner, clear it
            if self.equipment_id and self.equipment_id.partner_id.id not in partner_ids:
                self.equipment_id = False
                self.model_number = False
                self.serial_number = False
                self.part_number = False

        # Auto-detect Active AMC
        amcs = self.env['amc.contract'].search([
            ('contract_status', '!=', 'draft'),
            '|', ('partner_id', '=', p.id), ('partner_id', '=', company_partner.id)
        ])
        if len(amcs) == 1:
            self.amc_id = amcs[0].id
        elif not amcs:
            self.amc_id = False

        return {'domain': {'equipment_id': [('partner_id', 'in', partner_ids)]}}

    @api.onchange('equipment_id')
    def _onchange_equipment_id_sync_partner(self):
        if self.equipment_id:
            eq = self.equipment_id
            p = eq.partner_id
            if p:
                self.partner_id = p
                company_partner = p.commercial_partner_id or (p.parent_id if p.parent_id else p)
                self.site_name = eq.site_name or getattr(p, 'x_site_name', False) or getattr(company_partner, 'x_site_name', False) or False
                self.contact_person = eq.contact_person or p.name or False
                self.contact_number = eq.contact_number or getattr(p, 'phone', False) or getattr(p, 'mobile', False) or False
                self.email = eq.email or getattr(p, 'email', False) or False
            else:
                self.site_name = eq.site_name or False
                self.contact_person = eq.contact_person or False
                self.contact_number = eq.contact_number or False
                self.email = eq.email or False

            self.model_number = eq.model_number
            self.serial_number = eq.serial_number
            self.part_number = eq.part_number

            # Check if equipment is covered under an active AMC
            eq_amcs = self.env['amc.contract'].search([
                ('contract_status', '=', 'active'),
                ('line_ids.equipment_id', '=', eq.id)
            ], limit=1)
            if eq_amcs:
                self.amc_id = eq_amcs.id
            elif p:
                cust_amcs = self.env['amc.contract'].search([
                    ('contract_status', '!=', 'draft'),
                    '|', ('partner_id', '=', p.id), ('partner_id', '=', company_partner.id)
                ])
                if len(cust_amcs) == 1:
                    self.amc_id = cust_amcs.id

            if p:
                allowed_partners = (p | company_partner | p.child_ids).ids
                return {'domain': {'partner_id': [('id', 'in', allowed_partners)]}}
        else:
            # When Equipment is cleared in Form view, clear customer details & equipment specs
            self.partner_id = False
            self.site_name = False
            self.contact_person = False
            self.contact_number = False
            self.email = False
            self.model_number = False
            self.serial_number = False
            self.part_number = False
            self.amc_id = False
            return {'domain': {'partner_id': []}}
    
    # Complaint Details
    complaint_type_id = fields.Many2one(
        'service.ticket.complaint.type', 
        string='Complaint Type', 
        ondelete='restrict',
        tracking=True
    )
    complaint_type = fields.Selection([
        ('breakdown', 'Breakdown'),
        ('pm', 'PM'),
        ('free_call', 'Free Call'),
        ('installation', 'Installation')
    ], string='Legacy Complaint Type', default='breakdown')
    complaint_description = fields.Text(string='Complaint Description', tracking=True)
    priority = fields.Selection([
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low')
    ], string='Priority', default='medium', tracking=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'complaint_type_id' in fields_list and not res.get('complaint_type_id'):
            ct = self.env['service.ticket.complaint.type'].search([('name', '=ilike', 'Breakdown')], limit=1)
            if ct:
                res['complaint_type_id'] = ct.id
        res.update({
            'new_voucher_date': False,
            'new_voucher_user_ids': [(5, 0, 0)],
            'new_voucher_expense_type_id': False,
            'new_voucher_amount': 0.0,
            'new_voucher_description': False,
            'new_voucher_total_km': 0.0,
            'new_voucher_start_km': 0.0,
            'new_voucher_end_km': 0.0,
            'new_voucher_bill_file': False,
            'new_voucher_bill_filename': False,
        })
        return res

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            cid = vals.get('complaint_type_id')
            if cid:
                ct = self.env['service.ticket.complaint.type'].browse(cid)
                name_lower = (ct.name or '').strip().lower()
                if 'breakdown' in name_lower:
                    vals['complaint_type'] = 'breakdown'
                elif 'pm' in name_lower:
                    vals['complaint_type'] = 'pm'
                elif 'free' in name_lower:
                    vals['complaint_type'] = 'free_call'
                elif 'install' in name_lower:
                    vals['complaint_type'] = 'installation'
            elif vals.get('complaint_type') and not cid:
                code = vals.get('complaint_type')
                ct = self.env['service.ticket.complaint.type'].search([
                    ('name', '=ilike', 'Installation' if code == 'installation' else ('PM' if code == 'pm' else ('Free Call' if code == 'free_call' else 'Breakdown')))
                ], limit=1)
                if ct:
                    vals['complaint_type_id'] = ct.id
        records = super().create(vals_list)
        for rec in records:
            if rec.engineer_id and rec.engineer_id.partner_id:
                p_name = rec.partner_id.name if rec.partner_id else '-'
                s_name = rec.site_name or '-'
                v_date = rec.visit_date.strftime('%d/%m/%Y') if rec.visit_date else '-'
                c_desc = rec.complaint_description or 'No complaint description.'
                tck_title = f"{rec.ticket_id or 'Ticket'}: {rec.complaint_type_id.name if rec.complaint_type_id else 'Service Call'}"
                body_msg = (
                    f"<b>Service Ticket Assigned</b><br/>"
                    f"Ticket <b>{tck_title}</b> has been assigned to you by <b>{self.env.user.name}</b>.<br/>"
                    f"Customer: <b>{p_name}</b> (Site: <b>{s_name}</b>)<br/>"
                    f"Priority: <b>{rec.priority.title() if rec.priority else 'Medium'}</b> | Visit Date: <b>{v_date}</b><br/>"
                    f"Problem: {c_desc}"
                )
                partner_id = rec.engineer_id.partner_id.id
                # 1. Guarantee mail.message record in DB
                try:
                    self.env['mail.message'].sudo().create({
                        'model': 'service.ticket',
                        'res_id': rec.id,
                        'record_name': tck_title,
                        'subject': f"Ticket Assigned: {tck_title}",
                        'body': body_msg,
                        'message_type': 'notification',
                        'author_id': self.env.user.partner_id.id,
                        'partner_ids': [(6, 0, [partner_id])],
                    })
                except Exception:
                    try:
                        msg = rec.message_post(
                            body=body_msg,
                            subject=f"Ticket Assigned: {tck_title}",
                            partner_ids=[partner_id],
                            message_type='notification',
                            subtype_xmlid='mail.mt_comment',
                        )
                        if msg:
                            msg.sudo().write({'partner_ids': [(4, partner_id)]})
                    except Exception:
                        pass

                # 2. Native Odoo 17 Live Toast (simple_notification)
                try:
                    self.env['bus.bus']._sendone(
                        rec.engineer_id.partner_id,
                        'simple_notification',
                        {
                            'title': 'Service Ticket Assigned',
                            'message': f"Ticket {tck_title} has been assigned to you by {self.env.user.name}.",
                            'type': 'info',
                            'sticky': False,
                        }
                    )
                except Exception:
                    pass

                # 3. Custom CRM Notification Bus Event
                try:
                    self.env['bus.bus']._sendone(
                        rec.engineer_id.partner_id,
                        'crm_notification',
                        {
                            'title': 'Service Ticket Assigned',
                            'message': f"Ticket {tck_title} assigned to you.",
                            'model': 'service.ticket',
                            'res_id': rec.id,
                        }
                    )
                except Exception:
                    pass
                try:
                    self.env['crm.notification'].create_notification(
                        user=rec.engineer_id,
                        title=f'Service Ticket Assigned: {tck_title}',
                        summary=f"Ticket {tck_title} assigned by {self.env.user.name}. Customer: {p_name} ({s_name}), Priority: {rec.priority or 'Medium'}",
                        category='ticket',
                        sender=self.env.user,
                        res_model='service.ticket',
                        res_id=rec.id,
                        record_ref_name=rec.ticket_id or 'Service Ticket',
                    )
                except Exception:
                    pass
        return records

    def write(self, vals):
        cid = vals.get('complaint_type_id')
        if cid:
            ct = self.env['service.ticket.complaint.type'].browse(cid)
            name_lower = (ct.name or '').strip().lower()
            if 'breakdown' in name_lower:
                vals['complaint_type'] = 'breakdown'
            elif 'pm' in name_lower:
                vals['complaint_type'] = 'pm'
            elif 'free' in name_lower:
                vals['complaint_type'] = 'free_call'
            elif 'install' in name_lower:
                vals['complaint_type'] = 'installation'
        elif vals.get('complaint_type') and not cid:
            code = vals.get('complaint_type')
            ct = self.env['service.ticket.complaint.type'].search([
                ('name', '=ilike', 'Installation' if code == 'installation' else ('PM' if code == 'pm' else ('Free Call' if code == 'free_call' else 'Breakdown')))
            ], limit=1)
            if ct:
                vals['complaint_type_id'] = ct.id

        res = super().write(vals)

        if 'engineer_id' in vals and vals.get('engineer_id'):
            for rec in self:
                if rec.engineer_id and rec.engineer_id.partner_id:
                    p_name = rec.partner_id.name if rec.partner_id else '-'
                    s_name = rec.site_name or '-'
                    v_date = rec.visit_date.strftime('%d/%m/%Y') if rec.visit_date else '-'
                    c_desc = rec.complaint_description or 'No complaint description.'
                    ctype_name = rec.complaint_type_id.name if rec.complaint_type_id else (rec.complaint_type.title() if hasattr(rec, 'complaint_type') and rec.complaint_type else 'Service Call')
                    tck_title = f"{rec.ticket_id or 'Ticket'}: {ctype_name}"
                    body_msg = (
                        f"<b>Service Ticket Assigned</b><br/>"
                        f"Ticket <b>{tck_title}</b> has been assigned to you by <b>{self.env.user.name}</b>.<br/>"
                        f"Customer: <b>{p_name}</b> (Site: <b>{s_name}</b>)<br/>"
                        f"Priority: <b>{rec.priority.title() if rec.priority else 'Medium'}</b> | Visit Date: <b>{v_date}</b><br/>"
                        f"Problem: {c_desc}"
                    )
                    partner_id = rec.engineer_id.partner_id.id
                    msg = False
                    # 1. Guarantee mail.message record in DB with partner_ids linked directly
                    try:
                        msg = self.env['mail.message'].sudo().create({
                            'model': 'service.ticket',
                            'res_id': rec.id,
                            'record_name': tck_title,
                            'subject': f"Ticket Assigned: {tck_title}",
                            'body': body_msg,
                            'message_type': 'notification',
                            'author_id': self.env.user.partner_id.id,
                            'partner_ids': [(6, 0, [partner_id])],
                        })
                    except Exception:
                        try:
                            msg = rec.message_post(
                                body=body_msg,
                                subject=f"Ticket Assigned: {tck_title}",
                                message_type='comment',
                                subtype_xmlid='mail.mt_note',
                            )
                            if msg:
                                msg.sudo().write({'partner_ids': [(4, partner_id)]})
                        except Exception:
                            msg = False

                    # 2. Native Odoo 17 Live Toast (simple_notification)
                    try:
                        self.env['bus.bus']._sendone(
                            rec.engineer_id.partner_id,
                            'simple_notification',
                            {
                                'title': 'Service Ticket Assigned',
                                'message': f"Ticket {tck_title} has been assigned to you by {self.env.user.name}.",
                                'type': 'info',
                                'sticky': False,
                            }
                        )
                    except Exception:
                        pass

                    # 3. Custom CRM Notification Bus Event
                    try:
                        self.env['bus.bus']._sendone(
                            rec.engineer_id.partner_id,
                            'crm_notification',
                            {
                                'title': 'Service Ticket Assigned',
                                'message': f"Ticket {tck_title} assigned to you.",
                                'model': 'service.ticket',
                                'res_id': rec.id,
                            }
                        )
                    except Exception:
                        pass

                    # 4. Master Notification Record
                    try:
                        self.env['crm.notification'].create_notification(
                            user=rec.engineer_id,
                            title=f'Service Ticket Assigned: {tck_title}',
                            summary=f"Ticket {tck_title} assigned by {self.env.user.name}. Customer: {p_name} ({s_name}), Priority: {rec.priority or 'Medium'}",
                            category='ticket',
                            sender=self.env.user,
                            res_model='service.ticket',
                            res_id=rec.id,
                            record_ref_name=rec.ticket_id or 'Service Ticket',
                        )
                    except Exception:
                        pass
        return res

    # Assignment & Schedule
    engineer_id = fields.Many2one('res.users', string='Assigned Engineer', tracking=True)
    supporting_engineer_ids = fields.Many2many(
        'res.users',
        'service_ticket_supporting_engineer_rel',
        'ticket_id',
        'user_id',
        string='Supporting Engineers',
        tracking=True,
    )
    engineer_contact = fields.Char(string='Engineer Contact')
    engineer_email = fields.Char(string='Engineer Email')
    visit_date = fields.Date(string='Visit Date', tracking=True)

    @api.onchange('visit_date')
    def _onchange_visit_date_warning(self):
        if self.visit_date:
            today = fields.Date.today()
            if self.visit_date < today:
                inv_date = self.visit_date.strftime('%d-%m-%Y')
                today_str = today.strftime('%d-%m-%Y')
                self.visit_date = False
                return {
                    'warning': {
                        'title': _('Invalid Visit Date'),
                        'message': _("Visit Date (%s) cannot be a past date. Please select today (%s) or a future date.") % (inv_date, today_str),
                    }
                }

    @api.constrains('visit_date')
    def _check_visit_date(self):
        today = fields.Date.today()
        for rec in self:
            if rec.visit_date and rec.visit_date < today:
                raise ValidationError(_(
                    "Visit Date (%s) cannot be a past date. Please select today (%s) or a future date."
                ) % (rec.visit_date.strftime('%d-%m-%Y'), today.strftime('%d-%m-%Y')))

    # Service Report & Attachment
    report_number = fields.Char(string='Report No.', tracking=True)
    report_filename = fields.Char(string='Report Filename')
    report_attachment = fields.Binary(string='Report Attachment', attachment=True)

    def action_preview_service_report(self):
        """Action button for Service Report preview."""
        return True

    @api.model
    def action_get_report_preview_content(self, res_id=None, raw_b64=None, filename=None, field_name='report_attachment'):
        """Extract preview content for Service Ticket attachments (delegates to universal parser)."""
        if res_id:
            rec = self.sudo().browse(int(res_id))
            if rec.exists():
                raw_b64 = rec.report_attachment or raw_b64
                filename = rec.report_filename or filename

        return self.env['equipment.master'].action_get_invoice_preview_content(
            res_id=False, raw_b64=raw_b64, filename=filename
        )
    
    # Resolution & Sign-off
    root_cause = fields.Text(string='Root Cause')
    corrective_action = fields.Text(string='Corrective Action')
    spare_parts_used = fields.Char(string='Spare Parts Used')
    service_start_time = fields.Datetime(string='Service Start Time')
    service_end_time = fields.Datetime(string='Service End Time')
    voucher_line_ids = fields.One2many('service.ticket.voucher.line', 'ticket_id', string='Voucher Lines')
    draft_voucher_line_ids = fields.One2many('service.ticket.voucher.line', 'ticket_id', string='Pending Expenses', domain=[('status', '=', 'draft')])
    submitted_voucher_line_ids = fields.One2many('service.ticket.voucher.line', 'ticket_id', string='Submitted Vouchers', domain=[('status', '!=', 'draft')])
    voucher_batch_ids = fields.One2many('service.ticket.voucher.batch', 'ticket_id', string='Voucher Submissions', domain=[('line_ids', '!=', False)])
    has_submitted_batches = fields.Boolean(compute='_compute_has_submitted_batches', string='Has Submitted Vouchers')
    has_submitted_vouchers = fields.Boolean(compute='_compute_has_submitted_vouchers', string='Has Submitted Voucher Lines')
    customer_signature = fields.Binary(string='Customer Signature')
    engineer_signature = fields.Binary(string='Engineer Signature')
    
    # Status (5 Stages)
    ticket_status = fields.Selection([
        ('new', 'New'),
        ('contacted', 'Contacted'),
        ('ongoing', 'Ongoing'),
        ('pending', 'Pending'),
        ('closed', 'Close')
    ], string='Ticket Status', default='new', tracking=True)

    # Quick Add Voucher Fields on Ticket
    @api.depends('submitted_voucher_line_ids')
    def _compute_has_submitted_vouchers(self):
        for rec in self:
            rec.has_submitted_vouchers = bool(rec.sudo().submitted_voucher_line_ids)

    submitted_voucher_names = fields.Char(compute='_compute_submitted_voucher_names', string='Voucher IDs')

    @api.depends('voucher_batch_ids', 'voucher_batch_ids.name')
    def _compute_submitted_voucher_names(self):
        for rec in self:
            names = [b.name for b in rec.sudo().voucher_batch_ids if b.name]
            rec.submitted_voucher_names = ", ".join(names) if names else ''

    @api.depends('voucher_batch_ids', 'voucher_batch_ids.line_ids')
    def _compute_has_submitted_batches(self):
        for rec in self:
            rec.has_submitted_batches = any(batch.line_ids for batch in rec.sudo().voucher_batch_ids)

    submitted_vouchers_html = fields.Html(
        string='Submitted Expenses Display',
        compute='_compute_submitted_vouchers_html',
        sanitize=False,
    )

    @api.depends('voucher_batch_ids', 'voucher_batch_ids.line_ids', 'voucher_batch_ids.name', 'voucher_batch_ids.total_amount', 'voucher_batch_ids.status')
    def _compute_submitted_vouchers_html(self):
        for rec in self:
            rec.sudo()._separate_mixed_voucher_batches()
            batches = rec.voucher_batch_ids.filtered(lambda b: b.sudo().line_ids).sorted(key=lambda b: (b.submission_date or fields.Date.today(), b.id), reverse=True)
            if not batches:
                rec.submitted_vouchers_html = False
                continue

            html_parts = []
            for batch in batches:
                st = batch.status or 'submitted'
                badge_bg = '#fef3c7'
                badge_color = '#d97706'
                badge_border = '#fde68a'
                if st in ('approved', 'partially_approved'):
                    badge_bg = '#d1fae5'
                    badge_color = '#059669'
                    badge_border = '#86efac'
                elif st in ('paid', 'partially_paid'):
                    badge_bg = '#e0f2fe'
                    badge_color = '#0284c7'
                    badge_border = '#bae6fd'
                elif st == 'rejected':
                    badge_bg = '#fee2e2'
                    badge_color = '#dc2626'
                    badge_border = '#fca5a5'
                st_label = dict(batch._fields['status'].selection).get(st, st.replace('_', ' ').title())

                vch_name = batch.name or 'New'
                # Live compute unique expense dates from lines
                start_dates = [l.expense_date for l in batch.line_ids if l.expense_date]
                end_dates = [l.expense_date_to or l.expense_date for l in batch.line_ids if (l.expense_date_to or l.expense_date)]
                if start_dates and end_dates:
                    min_d = min(start_dates)
                    max_d = max(end_dates)
                    if min_d == max_d:
                        vch_exp_dates = min_d.strftime('%d/%m/%Y')
                    else:
                        vch_exp_dates = f"{min_d.strftime('%d/%m/%Y')} - {max_d.strftime('%d/%m/%Y')}"
                else:
                    vch_exp_dates = ''
                
                # Submission date when sent to manager
                sub_dt = batch.create_date or batch.submission_date
                vch_sub_date = sub_dt.strftime('%d/%m/%Y') if sub_dt else ''
                vch_emps = batch.all_employee_names or (batch.user_id.name if batch.user_id else '')

                strip_html = f"""
                <div class="d-flex align-items-center justify-content-between p-2 px-3 mb-2 rounded border bg-white shadow-sm flex-wrap" style="border-left: 4px solid #0b3d91 !important;">
                    <div class="d-flex align-items-center gap-2 flex-wrap">
                        <span class="fw-bold" style="color: #0b3d91; font-size: 13px;">Voucher ID:</span>
                        <span class="badge py-1 px-2 fw-bold" style="background-color: #e8f0fe; color: #0b3d91; border: 1px solid #b8d0f8; font-size: 13px;">{vch_name}</span>
                        <span class="text-muted fw-bold mx-1">|</span>
                        <span class="fw-bold text-dark" style="font-size: 13px;">Expense Date:</span>
                        <span class="badge py-1 px-2 fw-bold" style="background-color: #e8f0fe; color: #0b3d91; border: 1px solid #b8d0f8; font-size: 13px;">{vch_exp_dates}</span>
                        <span class="text-muted fw-bold mx-1">|</span>
                        <span class="fw-bold text-dark" style="font-size: 13px;">Submitted Date:</span>
                        <span class="badge py-1 px-2 fw-bold" style="background-color: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; font-size: 13px;">{vch_sub_date}</span>
                        <span class="text-muted fw-bold mx-1">|</span>
                        <span class="fw-bold text-dark" style="font-size: 13px;">Employee(s):</span>
                        <span class="badge py-1 px-2 fw-bold" style="background-color: #e8f0fe; color: #0b3d91; border: 1px solid #b8d0f8; font-size: 13px;">{vch_emps}</span>
                    </div>
                    <div>
                        <span class="badge py-1 px-2 fw-bold" style="background-color: {badge_bg}; color: {badge_color}; border: 1px solid {badge_border}; font-size: 12px; border-radius: 4px;">{st_label}</span>
                    </div>
                </div>
                """

                has_km = any(l.is_km_based for l in batch.line_ids)
                km_header = '<th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: right;">Total KM</th><th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: right;">Rate/KM (₹)</th>' if has_km else ''
                is_paid_stage = batch.status in ('paid', 'partially_paid')
                net_paid_header = '<th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: right; color: #0f766e;">Net Paid</th>' if is_paid_stage else ''

                rows_html = []
                for line in batch.line_ids:
                    l_date = line.expense_date.strftime('%d/%m/%Y') if line.expense_date else ''
                    l_emp = line.user_id.name if line.user_id else ''
                    l_type = line.expense_type_id.name if line.expense_type_id else ''
                    l_km = f"{line.total_km:.2f}" if line.is_km_based else "0.00"
                    l_rate = f"{line.rate_per_km:.2f}" if line.is_km_based else "0.00"
                    l_km_cells = f'<td style="padding: 8px; text-align: right;">{l_km}</td><td style="padding: 8px; text-align: right;">{l_rate}</td>' if has_km else ''
                    l_desc = line.description or ''
                    l_amt = f"₹ {line.amount:,.2f}" if line.amount else "₹ 0.00"
                    if line.status in ('approved', 'partially_approved', 'paid'):
                        eff_approved = line.approved_amount if line.approved_amount else line.amount
                        l_approved_amt = f"₹ {eff_approved:,.2f}" if eff_approved else "-"
                    else:
                        eff_approved = 0.0
                        l_approved_amt = "-"

                    if is_paid_stage:
                        if line.status in ('paid', 'partially_paid'):
                            net_paid = max(0.0, eff_approved - (line.amount_to_recover or 0.0))
                            if (line.amount_to_recover or 0.0) > 0:
                                l_net_paid_cell = f'<td style="padding: 8px; text-align: right; font-weight: 700; color: #0f766e;">₹ {net_paid:,.2f}</td>'
                            else:
                                l_net_paid_cell = f'<td style="padding: 8px; text-align: right; font-weight: 600; color: #1e293b;">₹ {net_paid:,.2f}</td>'
                        else:
                            l_net_paid_cell = '<td style="padding: 8px; text-align: center; color: #94a3b8;">-</td>'
                    else:
                        l_net_paid_cell = ''
                    
                    if line.bill_file or line.bill_attachment_ids:
                        if line.bill_attachment_ids:
                            fn = line.bill_attachment_ids[0].name or 'Bill'
                            if len(line.bill_attachment_ids) > 1:
                                fn = f"{fn} (+{len(line.bill_attachment_ids) - 1})"
                        else:
                            fn = line.bill_filename or 'Bill'
                        bill_link = f'<button type="button" class="btn btn-sm p-0 o_voucher_bill_preview_btn text-truncate" data-line-id="{line.id}" data-filename="{fn}" style="color: #0b3d91 !important; font-weight: 600; text-decoration: underline; max-width: 160px; display: inline-block; vertical-align: middle; border: none; background: transparent; cursor: pointer;" title="Preview {fn}">{fn}</button>'
                    else:
                        bill_link = '<span class="text-muted">-</span>'

                    l_st = line.status or 'submitted'
                    l_badge_bg = '#fef3c7'
                    l_badge_color = '#d97706'
                    l_badge_border = '#fde68a'
                    if l_st in ('approved', 'partially_approved'):
                        l_badge_bg = '#d1fae5'
                        l_badge_color = '#059669'
                        l_badge_border = '#86efac'
                    elif l_st in ('paid', 'partially_paid'):
                        if line.recovery_status == 'pending':
                            l_badge_bg = '#fef3c7'
                            l_badge_color = '#b45309'
                            l_badge_border = '#fde68a'
                        elif line.recovery_status == 'recovered':
                            l_badge_bg = '#dcfce7'
                            l_badge_color = '#15803d'
                            l_badge_border = '#86efac'
                        else:
                            l_badge_bg = '#e0f2fe'
                            l_badge_color = '#0284c7'
                            l_badge_border = '#bae6fd'
                    elif l_st == 'rejected':
                        l_badge_bg = '#fee2e2'
                        l_badge_color = '#dc2626'
                        l_badge_border = '#fca5a5'

                    if l_st in ('paid', 'partially_paid') and line.recovery_status == 'pending':
                        l_st_label = 'Paid (Recovery)'
                    elif l_st in ('paid', 'partially_paid') and line.recovery_status == 'recovered':
                        l_st_label = 'Paid (Recovered)'
                    else:
                        l_st_label = dict(line._fields['status'].selection).get(l_st, l_st.replace('_', ' ').title())
                    l_badge = f'<span class="badge py-1 px-2 fw-semibold" style="background-color: {l_badge_bg}; color: {l_badge_color}; border: 1px solid {l_badge_border}; border-radius: 4px;">{l_st_label}</span>'

                    l_reason = line.reject_reason or ''
                    if l_st == 'rejected' and l_reason:
                        l_reason_td = f'<span style="color: #334155; font-size: 12px; font-weight: 500;">{l_reason}</span>'
                    elif l_st in ('paid', 'partially_paid') and line.recovery_status == 'pending':
                        rec_str = f"Recovery (₹ {line.recovery_balance:,.2f})"
                        rec_note = f": {line.recovery_reason}" if line.recovery_reason else ""
                        l_reason_td = f'<span style="color: #b45309; font-size: 12px; font-weight: 600;">{rec_str}{rec_note}</span>'
                    elif l_st in ('paid', 'partially_paid') and line.recovery_status == 'recovered':
                        l_reason_td = f'<span style="color: #15803d; font-size: 12px; font-weight: 600;">Recovered (₹ {line.amount_recovered:,.2f})</span>'
                    else:
                        l_reason_td = '<span class="text-muted">-</span>'

                    row = f"""
                    <tr style="border-bottom: 1px solid #f1f5f9;">
                        <td style="padding: 8px;">{l_date}</td>
                        <td style="padding: 8px; font-weight: 500;">{l_emp}</td>
                        <td style="padding: 8px; font-weight: 600; color: #1e293b;">{l_type}</td>
                        {l_km_cells}
                        <td style="padding: 8px; color: #475569;">{l_desc}</td>
                        <td style="padding: 8px; text-align: right; font-weight: 600; color: #1e293b;">{l_amt}</td>
                        <td style="padding: 8px; text-align: right; font-weight: 600; color: #1e293b;">{l_approved_amt}</td>
                        {l_net_paid_cell}
                        <td style="padding: 8px; text-align: center;">{bill_link}</td>
                        <td style="padding: 8px; text-align: center;">{l_badge}</td>
                        <td style="padding: 8px;">{l_reason_td}</td>
                    </tr>
                    """
                    rows_html.append(row)

                batch_total_submitted = f"₹ {sum(l.amount or 0.0 for l in batch.line_ids):,.2f}"
                def _get_eff_approved(l):
                    return (l.approved_amount or l.amount or 0.0) if l.status in ('approved', 'paid') else 0.0
                total_app = sum(_get_eff_approved(l) for l in batch.line_ids)
                batch_total_approved = f"₹ {total_app:,.2f}"

                if is_paid_stage:
                    def _get_eff_net(l):
                        if l.status in ('paid', 'partially_paid'):
                            base = l.approved_amount or l.amount or 0.0
                            return max(0.0, base - (l.amount_to_recover or 0.0))
                        return 0.0
                    total_net = sum(_get_eff_net(l) for l in batch.line_ids)
                    net_subtotal_cell = f'<td style="padding: 8px; text-align: right; font-weight: 700; font-size: 13px; color: #0f766e;">₹ {total_net:,.2f}</td>'
                else:
                    net_subtotal_cell = ''

                col_span = 6 if has_km else 4

                table_html = f"""
                <div class="table-responsive mb-4">
                    <table class="table table-sm align-middle w-100" style="background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px; overflow: hidden; margin-bottom: 0;">
                        <thead style="background-color: #f8fafc; font-size: 13px; color: #475569; font-weight: 600;">
                            <tr>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6;">Expense Date</th>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6;">Employee</th>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6;">Expense Type</th>
                                {km_header}
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6;">Description</th>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: right;">Submitted Amount</th>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: right; color: #1e293b;">Approved Amount</th>
                                {net_paid_header}
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: center;">Bill</th>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6; text-align: center;">Status</th>
                                <th style="padding: 8px; border-bottom: 2px solid #dee2e6;">Reject Reason</th>
                            </tr>
                        </thead>
                        <tbody style="font-size: 13px;">
                            {''.join(rows_html)}
                        </tbody>
                        <tfoot style="background-color: #f8fafc; border-top: 2px solid #e2e8f0;">
                            <tr>
                                <td colspan="{col_span}" style="padding: 8px; text-align: right; font-weight: 700; color: #334155;">Subtotal:</td>
                                <td style="padding: 8px; text-align: right; font-weight: 700; font-size: 13px; color: #1e293b;">{batch_total_submitted}</td>
                                <td style="padding: 8px; text-align: right; font-weight: 700; font-size: 13px; color: #1e293b;">{batch_total_approved}</td>
                                {net_subtotal_cell}
                                <td colspan="3"></td>
                            </tr>
                        </tfoot>
                    </table>
                </div>
                """
                html_parts.append(strip_html + table_html)

            rec.submitted_vouchers_html = "".join(html_parts)

    new_voucher_user_ids = fields.Many2many(
        'res.users',
        'service_ticket_quick_voucher_user_rel',
        'ticket_id',
        'user_id',
        string='Employees / Team',
        domain="[('share', '=', False), ('id', 'not in', new_voucher_user_ids)]",
        help="Select one or multiple employees to divide the total expense cost."   
    )
    new_voucher_date = fields.Date(string='Expense Date')
    new_voucher_date_to = fields.Date(string='To Date')
    new_voucher_is_daily = fields.Boolean(compute='_compute_new_voucher_is_daily', string='Is Daily')
    new_voucher_days = fields.Integer(compute='_compute_new_voucher_days', string='Days Count')
    new_voucher_days_display_html = fields.Html(compute='_compute_new_voucher_days', string='Days Badge HTML')

    @api.depends('new_voucher_expense_type_id', 'new_voucher_expense_type_id.calculation_type', 'new_voucher_expense_type_id.is_km_based')
    def _compute_new_voucher_is_daily(self):
        for rec in self:
            rec.new_voucher_is_daily = bool(
                rec.new_voucher_expense_type_id and (
                    rec.new_voucher_expense_type_id.is_km_based or
                    rec.new_voucher_expense_type_id.calculation_type == 'daily'
                )
            )

    @api.depends('new_voucher_date', 'new_voucher_date_to', 'new_voucher_is_daily')
    def _compute_new_voucher_days(self):
        for rec in self:
            if rec.new_voucher_is_daily and rec.new_voucher_date and rec.new_voucher_date_to and rec.new_voucher_date_to >= rec.new_voucher_date:
                days = (rec.new_voucher_date_to - rec.new_voucher_date).days + 1
            else:
                days = 1
            rec.new_voucher_days = days
            rec.new_voucher_days_display_html = False

    new_voucher_bill_attachment_ids = fields.Many2many(
        'ir.attachment',
        'service_ticket_new_voucher_attachment_rel',
        'ticket_id',
        'attachment_id',
        string='Bills & Receipts',
    )
    new_voucher_expense_type_id = fields.Many2one('service.ticket.expense.type', string='Expense Type')
    allowed_voucher_expense_type_ids = fields.Many2many(
        'service.ticket.expense.type',
        compute='_compute_allowed_voucher_expense_type_ids',
        string='Allowed Expense Types',
    )

    @api.depends('new_voucher_user_ids')
    def _compute_allowed_voucher_expense_type_ids(self):
        all_types = self.env['service.ticket.expense.type'].search([('active', '=', True)])
        for rec in self:
            target_users = rec.new_voucher_user_ids or self.env.user
            allowed_ids = []
            for t in all_types:
                if not t.job_ids:
                    # Global expense type -> allowed for everyone
                    allowed_ids.append(t.id)
                else:
                    # Restricted expense type -> all target users must have an allowed job position
                    user_ok = True
                    for u in target_users:
                        u_jobs = t._get_user_job_positions(user=u)
                        if not any(j.id in u_jobs for j in t.job_ids):
                            user_ok = False
                            break
                    if user_ok:
                        allowed_ids.append(t.id)
            rec.allowed_voucher_expense_type_ids = all_types.browse(allowed_ids)

    @api.onchange('new_voucher_user_ids')
    def _onchange_new_voucher_user_ids_filter_type(self):
        self._compute_allowed_voucher_expense_type_ids()
        exp_type = self.new_voucher_expense_type_id
        if exp_type and exp_type.job_ids:
            for u in self.new_voucher_user_ids:
                u_jobs = exp_type._get_user_job_positions(user=u)
                if not any(j.id in u_jobs for j in exp_type.job_ids):
                    self.new_voucher_expense_type_id = False
                    break
        self._compute_new_voucher_budget_info_html()

    new_voucher_budget_info_html = fields.Html(
        compute='_compute_new_voucher_budget_info_html',
        string='Budget Info Display',
        sanitize=False,
    )

    def _get_user_role_display(self, user):
        """Returns the Job Position title dynamically for any user/employee/manager."""
        if not user:
            return ""
        if getattr(user, 'crm_job_id', None) and user.crm_job_id:
            return user.crm_job_id.name
        job_ids = self.env['service.ticket.expense.type']._get_user_job_positions(user=user)
        if job_ids:
            exp_type = getattr(self, 'new_voucher_expense_type_id', None)
            if exp_type:
                for rule in exp_type.limit_rule_ids:
                    if rule.active:
                        matched = rule.job_ids.filtered(lambda j: j.id in job_ids)
                        if matched:
                            return matched[0].name
            job = self.env['hr.job'].sudo().browse(list(job_ids)[0])
            if job.exists():
                return job.name
        return ""

    # Removed auto-recomputing on every focus/blur to prevent unwanted page re-renders/freezes
    def _onchange_new_voucher_inputs_warning(self):
        pass

    @api.depends('new_voucher_user_ids', 'new_voucher_expense_type_id', 'new_voucher_amount', 'new_voucher_total_km')
    def _compute_new_voucher_budget_info_html(self):
        for rec in self:
            exp_type = rec.new_voucher_expense_type_id
            if not exp_type:
                rec.new_voucher_budget_info_html = False
                continue

            target_users = rec.new_voucher_user_ids or (rec.engineer_id or self.env.user)
            if not target_users:
                rec.new_voucher_budget_info_html = False
                continue

            pill_badge = "background:#e0f2fe; color:#0369a1; border:1px solid #bae6fd; font-weight:600; border-radius:9999px; padding:2px 10px; white-space:nowrap;"
            pill_total = "background:#e0f2fe; color:#0369a1; border:1px solid #bae6fd; font-weight:700; border-radius:9999px; padding:2px 10px; white-space:nowrap;"

            emp_names = ", ".join(target_users.mapped('name')) if target_users else ''

            if exp_type.is_km_based:
                items_html = []
                for u in target_users:
                    role_name = rec._get_user_role_display(u)
                    role_str = f" ({role_name})" if role_name else ""
                    rate = exp_type.get_effective_km_rate(user=u)
                    items_html.append(f"<span class='badge' style='{pill_badge}'>{u.name}{role_str}: ₹{rate:,.2f}/KM</span>")

                missing_km_html = ""

                rec.new_voucher_budget_info_html = f"""
                <div class="d-flex align-items-center gap-2 flex-wrap py-1" style="font-size:12px; color:#0c4a6e; line-height:1.6; row-gap:6px;">
                    <span style="white-space:nowrap;">Allowed Rate for <strong>KM Expense</strong>:</span>
                    {" ".join(items_html)}
                </div>
                """
            else:
                total_limit = 0.0
                has_any_limit = False
                items_html = []
                days = rec.new_voucher_days if exp_type.calculation_type == 'daily' else 1
                days_label = f" ({days} Days)" if (exp_type.calculation_type == 'daily' and days > 1) else ""
                for u in target_users:
                    role_name = rec._get_user_role_display(u)
                    role_str = f" ({role_name})" if role_name else ""
                    base_limit = exp_type.get_effective_budget_limit(user=u)
                    limit = base_limit * days
                    if limit > 0:
                        has_any_limit = True
                        total_limit += limit
                        items_html.append(f"<span class='badge' style='{pill_badge}'>{u.name}{role_str}: ₹{limit:,.2f}{days_label}</span>")
                    else:
                        items_html.append(f"<span class='badge' style='background:#f1f5f9; color:#475569; border:1px solid #cbd5e1; border-radius:9999px; padding:2px 10px; white-space:nowrap;'>{u.name}{role_str}: No Limit</span>")

                entered_amount = rec.new_voucher_amount or 0.0
                is_exceeded = bool(has_any_limit and total_limit > 0 and entered_amount > total_limit)
                diff = entered_amount - total_limit if is_exceeded else 0.0

                if exp_type.calculation_type == 'daily':
                    unit_label = f" / {days} Days" if days > 1 else " / day"
                else:
                    unit_label = " / visit"
                if len(target_users) > 1 and has_any_limit:
                    rec.new_voucher_budget_info_html = f"""
                    <div class="d-flex align-items-center gap-2 flex-wrap py-1" style="font-size:12px; color:#0c4a6e; line-height:1.6; row-gap:6px;">
                        <span style="white-space:nowrap;">Allowed Limit for <strong>Group Budget Pool</strong>:</span>
                        <span class="badge" style="{pill_total}">₹{total_limit:,.2f}{unit_label}</span>
                        <span class="text-muted fw-bold mx-1">|</span>
                        {" ".join(items_html)}
                    </div>
                    """
                elif has_any_limit:
                    u = target_users[:1]
                    role_name = rec._get_user_role_display(u)
                    role_str = f" ({role_name})" if role_name else ""
                    rec.new_voucher_budget_info_html = f"""
                    <div class="d-flex align-items-center gap-2 flex-wrap py-1" style="font-size:12px; color:#0c4a6e; line-height:1.6; row-gap:6px;">
                        <span style="white-space:nowrap;">Allowed Limit for <strong>{u.name}{role_str}</strong>:</span>
                        <span class="badge" style="{pill_total}">₹{total_limit:,.2f}{unit_label}</span>
                    </div>
                    """
                else:
                    rec.new_voucher_budget_info_html = f"""
                    <div class="py-1" style="font-size:12px; color:#64748b;">
                        <span>No budget limit restriction for this expense type.</span>
                    </div>
                    """

    has_km_lines = fields.Boolean(compute='_compute_has_km_lines', string='Has KM Lines')

    @api.depends('voucher_line_ids.is_km_based')
    def _compute_has_km_lines(self):
        for rec in self:
            rec.has_km_lines = any(line.is_km_based for line in rec.voucher_line_ids)

    new_voucher_is_km = fields.Boolean(compute='_compute_new_voucher_is_km', string='Is KM Based')

    @api.depends('new_voucher_expense_type_id', 'new_voucher_expense_type_id.is_km_based')
    def _compute_new_voucher_is_km(self):
        for rec in self:
            rec.new_voucher_is_km = bool(rec.new_voucher_expense_type_id and rec.new_voucher_expense_type_id.is_km_based)
    
    new_voucher_start_km = fields.Float(string='Start KM')
    new_voucher_end_km = fields.Float(string='End KM')
    new_voucher_total_km = fields.Float(string='Total KM')
    new_voucher_rate_per_km = fields.Float(
        compute='_compute_new_voucher_rate_per_km', 
        string='Rate/KM (₹)', 
        readonly=True
    )
    new_voucher_description = fields.Char(string='Description')
    new_voucher_amount = fields.Monetary(
        string='Amount', 
        currency_field='currency_id',
        default=0.0
    )
    new_voucher_bill_file = fields.Binary(string='Upload Bill')
    new_voucher_bill_filename = fields.Char(string='Bill Filename')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.depends('new_voucher_expense_type_id', 'new_voucher_user_ids', 'engineer_id')
    def _compute_new_voucher_rate_per_km(self):
        for rec in self:
            if rec.new_voucher_expense_type_id and rec.new_voucher_expense_type_id.is_km_based:
                target_u = (rec.new_voucher_user_ids and rec.new_voucher_user_ids[:1]) or rec.engineer_id or self.env.user
                rec.new_voucher_rate_per_km = rec.new_voucher_expense_type_id.get_effective_km_rate(user=target_u)
            else:
                rec.new_voucher_rate_per_km = 0.0

    @api.onchange('new_voucher_expense_type_id', 'new_voucher_start_km', 'new_voucher_end_km', 'new_voucher_user_ids', 'engineer_id')
    def _onchange_new_voucher_expense_type(self):
        if self.new_voucher_start_km and self.new_voucher_end_km and self.new_voucher_end_km >= self.new_voucher_start_km:
            self.new_voucher_total_km = round(self.new_voucher_end_km - self.new_voucher_start_km, 2)
        if self.new_voucher_expense_type_id:
            self.new_voucher_is_km = bool(self.new_voucher_expense_type_id.is_km_based)
            if self.new_voucher_is_km:
                target_u = (self.new_voucher_user_ids and self.new_voucher_user_ids[:1]) or self.engineer_id or self.env.user
                rate = self.new_voucher_expense_type_id.get_effective_km_rate(user=target_u)
                self.new_voucher_rate_per_km = rate
                if self.new_voucher_total_km and rate:
                    self.new_voucher_amount = round(self.new_voucher_total_km * rate, 2)
                elif not self.new_voucher_total_km:
                    self.new_voucher_amount = 0.0
            else:
                self.new_voucher_total_km = 0.0
                self.new_voucher_start_km = 0.0
                self.new_voucher_end_km = 0.0
                self.new_voucher_rate_per_km = 0.0
        else:
            self.new_voucher_is_km = False
            self.new_voucher_total_km = 0.0
            self.new_voucher_rate_per_km = 0.0

    def _onchange_voucher_dates_update_pool(self):
        pass

    def _onchange_new_voucher_amount_warning(self):
        pass

    def action_add_voucher_line(self):
        self.ensure_one()
        missing_fields = []
        if not self.new_voucher_user_ids:
            missing_fields.append("Employee(s)")
        if not self.new_voucher_date:
            missing_fields.append("Expense Date")
        if self.new_voucher_is_daily and not self.new_voucher_date_to:
            missing_fields.append("To Date")
        if not self.new_voucher_expense_type_id:
            missing_fields.append("Expense Type")
        if not self.new_voucher_amount or self.new_voucher_amount <= 0:
            missing_fields.append("Amount")

        if missing_fields:
            fields_str = ", ".join(missing_fields)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Missing Required Fields',
                    'message': f"Please fill in the required field(s): {fields_str}.",
                    'type': 'warning',
                    'sticky': False,
                }
            }

        exp_date = self.new_voucher_date
        today = fields.Date.context_today(self)
        if exp_date and exp_date > today:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Invalid Expense Date',
                    'message': 'Expense Date cannot be in the future.',
                    'type': 'warning',
                    'sticky': False,
                }
            }

        if self.new_voucher_is_daily and self.new_voucher_date_to:
            if self.new_voucher_date_to > today:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Invalid To Date',
                        'message': 'To Date cannot be in the future.',
                        'type': 'warning',
                        'sticky': False,
                    }
                }
            if self.new_voucher_date_to < exp_date:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Invalid Date Range',
                        'message': 'To Date cannot be earlier than From Date.',
                        'type': 'warning',
                        'sticky': False,
                    }
                }

        target_users = self.new_voucher_user_ids
        user_count = len(target_users)
        exp_type = self.new_voucher_expense_type_id

        # Validate that all target users are authorized for this expense type
        if exp_type.job_ids:
            for u in target_users:
                u_jobs = exp_type._get_user_job_positions(user=u)
                if not any(j.id in u_jobs for j in exp_type.job_ids):
                    allowed_names = ", ".join(exp_type.job_ids.mapped('name'))
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': 'Job Position Restricted',
                            'message': f"Expense Type '{exp_type.name}' is only allowed for Job Position(s): {allowed_names}. Employee '{u.name}' is not authorized.",
                            'type': 'danger',
                            'sticky': True,
                        }
                    }

        split_km = round(self.new_voucher_total_km / user_count, 2) if (user_count > 0 and self.new_voucher_is_km) else self.new_voucher_total_km

        # 1. Determine each user's specific limit for this expense category
        # If calculation_type is 'daily', multiply by days count
        days = self.new_voucher_days if exp_type.calculation_type == 'daily' else 1
        user_limits = {}
        for u in target_users:
            user_limits[u.id] = exp_type.get_effective_budget_limit(user=u) * days

        # 2. Proportional Split Calculation
        total_budget = sum(user_limits.values())
        has_positive_limits = total_budget > 0 and all(user_limits[u.id] > 0 for u in target_users)

        user_splits = {}
        exceeded_users = []
        if not exp_type.is_km_based and has_positive_limits:
            for u in target_users:
                u_ratio = user_limits[u.id] / total_budget
                u_raw = round(self.new_voucher_amount * u_ratio, 2)
                u_lim = user_limits[u.id]
                if u_raw > u_lim:
                    exceeded_users.append((u, u_raw, u_lim))
                user_splits[u.id] = u_raw
        else:
            raw_split = round(self.new_voucher_amount / user_count, 2) if user_count > 0 else self.new_voucher_amount
            for u in target_users:
                u_lim = user_limits.get(u.id, 0.0)
                if not exp_type.is_km_based and u_lim > 0 and raw_split > u_lim:
                    exceeded_users.append((u, raw_split, u_lim))
                user_splits[u.id] = raw_split

        if not exp_type.is_km_based and exceeded_users and not self.env.context.get('voucher_budget_confirmed'):
            items_str = "".join([f"<li><strong>{u.name}</strong>: Entered share is <strong>₹{raw:,.2f}</strong>, but this voucher can only pass up to allowed budget limit of <strong>₹{lim:,.2f}</strong>.</li>" for u, raw, lim in exceeded_users])
            msg = f"""
            <div class="p-2" style="font-size:13px; color:#1e293b;">
                <p class="mb-2">The entered bill amount exceeds the allowed budget limit for the following person(s):</p>
                <ul class="mb-0 ps-3" style="color:#b91c1c;">
                    {items_str}
                </ul>
            </div>
            """
            wiz = self.env['service.ticket.voucher.budget.confirm.wizard'].create({
                'ticket_id': self.id,
                'message_html': msg,
            })
            return {
                'name': _('Budget Limit Notice'),
                'type': 'ir.actions.act_window',
                'res_model': 'service.ticket.voucher.budget.confirm.wizard',
                'res_id': wiz.id,
                'view_mode': 'form',
                'target': 'new',
            }

        km_val = self.new_voucher_total_km if exp_type.is_km_based else 0.0
        split_km = round(km_val / user_count, 2) if (user_count > 0 and exp_type.is_km_based) else km_val

        login_user = self.env.user
        bill_file = self.new_voucher_bill_file
        bill_filename = self.new_voucher_bill_filename
        if not bill_file and self.new_voucher_bill_attachment_ids:
            first_att = self.new_voucher_bill_attachment_ids[0]
            bill_file = first_att.datas
            bill_filename = first_att.name

        for u in target_users:
            dept = u.crm_department_id or (u.crm_job_id and u.crm_job_id.department_id) or False
            other_names = ", ".join([other.name for other in target_users if other.id != u.id and other.id != login_user.id])
            user_rate = exp_type.get_effective_km_rate(user=u) or self.new_voucher_rate_per_km or 0.0
            line_amt = round(split_km * user_rate, 2) if exp_type.is_km_based else user_splits.get(u.id, 0.0)
            self.env['service.ticket.voucher.line'].sudo().create({
                'ticket_id': self.id,
                'expense_date': exp_date,
                'expense_date_to': self.new_voucher_date_to if (exp_type.is_km_based or exp_type.calculation_type == 'daily') else False,
                'user_id': u.id,
                'submitted_by_user_id': login_user.id,
                'other_employee_names': other_names or '',
                'department_id': dept.id if dept else False,
                'expense_type_id': exp_type.id,
                'is_km_based': exp_type.is_km_based,
                'total_km': split_km if exp_type.is_km_based else 0.0,
                'rate_per_km': user_rate if exp_type.is_km_based else 0.0,
                'description': self.new_voucher_description or '',
                'amount': line_amt,
                'bill_file': bill_file,
                'bill_filename': bill_filename,
                'bill_attachment_ids': [(6, 0, self.new_voucher_bill_attachment_ids.ids)] if self.new_voucher_bill_attachment_ids else False,
                'status': 'draft',
            })

        self.sudo().write({
            'new_voucher_date': False,
            'new_voucher_date_to': False,
            'new_voucher_expense_type_id': False,
            'new_voucher_user_ids': [(5, 0, 0)],
            'new_voucher_start_km': 0.0,
            'new_voucher_end_km': 0.0,
            'new_voucher_total_km': 0.0,
            'new_voucher_description': False,
            'new_voucher_amount': 0.0,
            'new_voucher_bill_file': False,
            'new_voucher_bill_filename': False,
            'new_voucher_bill_attachment_ids': [(5, 0, 0)],
        })
        return False

    def action_clear_voucher_fields(self):
        """ Clears all Quick Add Expense inputs instantly without reloading the entire ticket """
        self.ensure_one()
        self.sudo().write({
            'new_voucher_date': False,
            'new_voucher_date_to': False,
            'new_voucher_expense_type_id': False,
            'new_voucher_user_ids': [(5, 0, 0)],
            'new_voucher_start_km': 0.0,
            'new_voucher_end_km': 0.0,
            'new_voucher_total_km': 0.0,
            'new_voucher_description': False,
            'new_voucher_amount': 0.0,
            'new_voucher_bill_file': False,
            'new_voucher_bill_filename': False,
            'new_voucher_bill_attachment_ids': [(5, 0, 0)],
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    # Group Voucher Submission fields & helpers
    voucher_employee_names = fields.Char(compute='_compute_voucher_strip', string='Employees')
    voucher_employee_count = fields.Integer(compute='_compute_voucher_strip', string='Employee Count')
    voucher_draft_dates = fields.Char(compute='_compute_voucher_strip', string='Expense Dates')
    has_draft_vouchers = fields.Boolean(compute='_compute_voucher_strip', string='Has Draft Vouchers')
    show_voucher_strip = fields.Boolean(compute='_compute_voucher_strip', string='Show Voucher Strip')
    total_voucher_amount = fields.Monetary(compute='_compute_voucher_strip', string='Total Voucher Amount', currency_field='currency_id')

    @api.depends('voucher_line_ids', 'voucher_line_ids.status', 'voucher_line_ids.user_id', 'voucher_line_ids.amount', 'voucher_line_ids.expense_date', 'voucher_line_ids.expense_date_to')
    def _compute_voucher_strip(self):
        for rec in self:
            names = []
            has_draft = False
            total_amt = 0.0
            draft_lines = rec.sudo().voucher_line_ids.filtered(lambda l: l.status == 'draft')
            for line in draft_lines:
                has_draft = True
                total_amt += line.amount or 0.0
                if line.user_id and line.user_id.name and line.user_id.name not in names:
                    names.append(line.user_id.name)
            start_dates = [l.expense_date for l in draft_lines if l.expense_date]
            end_dates = [l.expense_date_to or l.expense_date for l in draft_lines if (l.expense_date_to or l.expense_date)]
            if start_dates and end_dates:
                min_d = min(start_dates)
                max_d = max(end_dates)
                if min_d == max_d:
                    rec.voucher_draft_dates = min_d.strftime('%d/%m/%Y')
                else:
                    rec.voucher_draft_dates = f"{min_d.strftime('%d/%m/%Y')} - {max_d.strftime('%d/%m/%Y')}"
            else:
                rec.voucher_draft_dates = ""
            rec.voucher_employee_names = ", ".join(names) if names else ''
            rec.voucher_employee_count = len(names)
            rec.has_draft_vouchers = has_draft
            rec.show_voucher_strip = has_draft
            rec.total_voucher_amount = total_amt

    def _separate_mixed_voucher_batches(self):
        """Do not split batches by expense date; vouchers are grouped by submission date."""
        pass

    def _get_voucher_approver_for_employee(self, emp):
        """Resolves the voucher approver strictly from Voucher Configuration.
        1. If user is a Department Head: goes directly to Global Voucher Manager or Admin.
        2. Regular Employee:
           - Check Voucher Configuration row for Employee's Department:
             If Active is ON: designated Voucher Approver (or Department Head on that row).
           - Check Managing Department with Employee's Department in 'Additional / Sub-Departments' (Active ON).
           - Otherwise: Global Authorized Expense Manager.
           - Otherwise: Administrator fallback.
        (Direct manager / reports to from user profile is NEVER used for vouchers).
        """
        admin_user = self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users'].sudo().search([('id', '=', 2)], limit=1)
        if not emp:
            all_companies = self.env['res.company'].sudo().search([])
            global_mgr = all_companies.mapped('crm_authorized_expense_manager_ids').filtered(lambda u: u.active)[:1]
            return global_mgr or admin_user

        emp = emp.sudo()
        company = emp.company_id or self.env.company
        real_uid = emp._origin.id if getattr(emp, '_origin', None) and emp._origin.id else (emp.id if isinstance(emp.id, int) else False)
        emp_rec = emp.employee_id or (self.env['hr.employee'].sudo().search([('user_id', '=', real_uid)], limit=1) if real_uid else False)
        emp_dept = (emp.crm_department_id or (emp_rec and emp_rec.department_id) or (emp.crm_job_id and emp.crm_job_id.department_id) or False)

        all_companies = self.env['res.company'].sudo().search([])
        global_mgrs = all_companies.mapped('crm_authorized_expense_manager_ids').filtered(lambda u: u.active and u.id not in (1, 2) and u.id != emp.id)
        fallback = global_mgrs[:1] or admin_user

        # Check if this user is a Department Head or designated Voucher Approver in Voucher Configuration
        is_dept_head = False
        if emp_dept:
            emp_dept = emp_dept.sudo()
            if (emp_dept.manager_user_id and emp_dept.manager_user_id.id == emp.id) or (emp_dept.voucher_manager_id and emp_dept.voucher_manager_id.id == emp.id):
                is_dept_head = True

        # Department Heads submit vouchers directly to Global Manager / Admin
        if is_dept_head:
            return fallback

        # Regular Employees: Look up Voucher Configuration
        approver = False
        if emp_dept:
            # 1. Primary department row with Active = True
            if emp_dept.voucher_approval_active:
                eff_app = emp_dept.voucher_manager_id or emp_dept.manager_user_id
                if eff_app and eff_app.active and eff_app.id != emp.id:
                    approver = eff_app

            # 2. Managing department with this dept in Extra / Sub-Departments (Active = True)
            if not approver:
                managing_dept = self.env['hr.department'].sudo().search([
                    ('voucher_approval_active', '=', True),
                    ('extra_department_ids', 'in', [emp_dept.id]),
                ], limit=1)
                if managing_dept:
                    eff_app = managing_dept.voucher_manager_id or managing_dept.manager_user_id
                    if eff_app and eff_app.active and eff_app.id != emp.id:
                        approver = eff_app

        return approver or fallback

    def action_submit_all_vouchers(self):
        """Submit all draft voucher lines into a single batch based on submission date."""
        self.ensure_one()
        draft_lines = self.voucher_line_ids.filtered(lambda l: l.status == 'draft')
        if not draft_lines:
            draft_lines = self.voucher_line_ids.filtered(lambda l: l.status not in ('approved', 'rejected') and not l.batch_id)
        if not draft_lines:
            return True

        primary_emp = draft_lines[0].user_id if draft_lines else False
        dept_approver = self._get_voucher_approver_for_employee(primary_emp)
        approver_uid = dept_approver.id if dept_approver else 2
        submit_date = fields.Date.context_today(self)
        ticket_name = self.ticket_id or self.name or 'TCK'

        all_names = []
        for emp in draft_lines.mapped('user_id'):
            if emp.name and emp.name not in all_names:
                all_names.append(emp.name)
        for line in draft_lines:
            if line.other_employee_names:
                for n in line.other_employee_names.split(','):
                    n_clean = n.strip()
                    if n_clean and n_clean not in all_names:
                        all_names.append(n_clean)

        combined_emp_names = ", ".join(all_names)
        submitter_user = self.env.user if self.env.user and self.env.user.id != 1 else (primary_emp or self.engineer_id)
        submitter_name = submitter_user.name if submitter_user else ''
        other_names_list = [n for n in all_names if n != submitter_name]
        other_team_names = ", ".join(other_names_list)

        # Batch name: use configured Voucher sequence (Shared or Ticket), fallback to VCH/ticket/date
        seq_val = self.env['ir.sequence'].next_by_code('shared.voucher.seq') or self.env['ir.sequence'].next_by_code('service.ticket.voucher.seq')
        if seq_val:
            batch_name = seq_val
        else:
            d_str = submit_date.strftime('%d-%b-%Y')
            base_name = f"VCH/{ticket_name}/{d_str}"
            existing_count = self.env['service.ticket.voucher.batch'].search_count([
                ('ticket_id', '=', self.id),
                ('name', '=like', f"{base_name}%")
            ])
            if existing_count == 0:
                batch_name = base_name
            else:
                batch_name = f"{base_name}-{existing_count + 1:02d}"

        submitter_id = self.env.user.id if self.env.user and self.env.user.id != 1 else (primary_emp.id if primary_emp else 2)
        batch_rec = self.env['service.ticket.voucher.batch'].create({
            'ticket_id': self.id,
            'name': batch_name,
            'submission_date': submit_date,
            'user_id': primary_emp.id if primary_emp else False,
            'submitted_by_user_id': submitter_id,
            'expense_manager_id': approver_uid,
            'other_employee_names': other_team_names,
            'all_employee_names': combined_emp_names,
        })

        draft_lines.write({
            'status': 'submitted',
            'batch_id': batch_rec.id,
            'submitted_by_user_id': submitter_id,
            'expense_manager_id': approver_uid,
        })

        # Post notification to designated approver
        if dept_approver and dept_approver.partner_id:
            batch_tot = sum(draft_lines.mapped('amount'))
            exp_names = ", ".join(filter(None, set(draft_lines.mapped('expense_type_id.name'))))
            tck_name = self.ticket_id or self.name or 'Service Ticket'
            body_msg = (
                f"<b>New Voucher Approval Request</b><br/>"
                f"Voucher <b>{batch_name}</b> submitted by <b>{submitter_name}</b> for approval.<br/>"
                f"Amount: <b>₹ {batch_tot:,.2f}</b><br/>"
                f"Ticket: <b>{tck_name}</b> | Expenses: <b>{exp_names}</b>"
            )
            msg = batch_rec.message_post(
                body=body_msg,
                subject=f"Voucher Approval: {batch_name}",
                partner_ids=[dept_approver.partner_id.id],
                message_type='notification',
                subtype_xmlid='mail.mt_comment',
            )
            if msg:
                try:
                    msg.sudo().write({'partner_ids': [(4, dept_approver.partner_id.id)]})
                except Exception:
                    pass
            try:
                self.env['bus.bus']._sendone(
                    dept_approver.partner_id,
                    'crm_notification',
                    {
                        'title': 'Voucher Approval Request',
                        'message': f"Voucher {batch_name} submitted by {submitter_name} (₹ {batch_tot:,.2f}).",
                        'model': 'service.ticket.voucher.batch',
                        'res_id': batch_rec.id,
                    }
                )
            except Exception:
                pass
            try:
                self.env['crm.notification'].create_notification(
                    user=dept_approver,
                    title='Voucher Approval Request',
                    summary=f"Voucher {batch_name} submitted by {submitter_name} (₹ {batch_tot:,.2f}).",
                    category='voucher',
                    sender=self.env.user,
                    res_model='service.ticket.voucher.batch',
                    res_id=batch_rec.id,
                    record_ref_name=batch_name,
                )
            except Exception:
                pass

        self.invalidate_recordset()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Vouchers Submitted'),
                'message': _('Vouchers submitted for approval successfully.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            }
        }

    stage_visible = fields.Char(compute='_compute_stage_visible', store=False)
    @api.depends('ticket_status')
    def _compute_stage_visible(self):
        for rec in self:
            rec.stage_visible = rec.ticket_status or 'new'

    def action_move_to_contacted(self):
        self.write({'ticket_status': 'contacted'})

    def action_move_to_ongoing(self):
        self.write({'ticket_status': 'ongoing'})

    def action_move_to_pending(self):
        self.write({'ticket_status': 'pending'})

    def action_move_to_closed(self):
        self.write({'ticket_status': 'closed'})

    def action_rollback_to_new(self):
        for rec in self:
            if rec.submitted_voucher_line_ids:
                raise UserError(_("Cannot rollback to New because voucher(s) have already been submitted for approval."))
            if rec.draft_voucher_line_ids:
                raise UserError(_("Cannot rollback to New because %d draft expense line(s) exist. Please delete or clear them in the Voucher tab before rolling back.") % len(rec.draft_voucher_line_ids))
        self.write({'ticket_status': 'new'})

    def action_rollback_to_contacted(self):
        for rec in self:
            if rec.submitted_voucher_line_ids:
                raise UserError(_("Cannot rollback to Contacted because voucher(s) have already been submitted for approval."))
            if rec.draft_voucher_line_ids:
                raise UserError(_("Cannot rollback to Contacted because %d draft expense line(s) exist. Please delete or clear them in the Voucher tab before rolling back.") % len(rec.draft_voucher_line_ids))
        self.write({'ticket_status': 'contacted'})

    def action_rollback_to_ongoing(self):
        self.write({'ticket_status': 'ongoing'})

    def write(self, vals):
        return super(ServiceTicket, self).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('service.ticket.seq') or _('New')
        return super(ServiceTicket, self).create(vals_list)

    def copy(self, default=None):
        default = dict(default or {})
        if 'ticket_id' not in default:
            orig_id = self.ticket_id or ''
            match = re.search(r'^(.*?)(\d+)$', orig_id)
            if match:
                prefix = match.group(1)
                num_str = match.group(2)
                num_len = len(num_str)
                next_num = int(num_str) + 1
                new_id = f"{prefix}{str(next_num).zfill(num_len)}"
                while self.search_count([('ticket_id', '=', new_id)]):
                    next_num += 1
                    new_id = f"{prefix}{str(next_num).zfill(num_len)}"
                default['ticket_id'] = new_id
            else:
                default['ticket_id'] = f"{orig_id}-1"
        if 'name' not in default:
            default['name'] = default['ticket_id']
        default.update({
            'new_voucher_date': fields.Date.today(),
            'new_voucher_user_ids': [(5, 0, 0)],
            'new_voucher_expense_type_id': False,
            'new_voucher_amount': 0.0,
            'new_voucher_description': False,
            'new_voucher_total_km': 0.0,
            'new_voucher_start_km': 0.0,
            'new_voucher_end_km': 0.0,
            'new_voucher_bill_file': False,
            'new_voucher_bill_filename': False,
        })
        return super(ServiceTicket, self).copy(default)


    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            equipments = self.env['equipment.master'].search([('partner_id', '=', self.partner_id.id)])
            if len(equipments) == 1:
                eq = equipments[0]
                self.equipment_id = eq
                self.site_name = eq.site_name
                self.contact_person = eq.contact_person
                self.contact_number = eq.contact_number
                self.email = eq.email
                self.model_number = eq.model_number
                self.serial_number = eq.serial_number
                self.part_number = eq.part_number
            else:
                if self.equipment_id and self.equipment_id.partner_id != self.partner_id:
                    self.equipment_id = False
                    self.model_number = False
                    self.serial_number = False
                    self.part_number = False
                self.contact_person = self.partner_id.name
                self.contact_number = getattr(self.partner_id, 'phone', False) or getattr(self.partner_id, 'mobile', False) or False
                self.email = getattr(self.partner_id, 'email', False) or False
                self.site_name = getattr(self.partner_id, 'x_site_name', False) or False
            return {'domain': {'equipment_id': [('partner_id', '=', self.partner_id.id)]}}
        return {'domain': {'equipment_id': []}}


    @api.onchange('equipment_id')
    def _onchange_equipment_id(self):
        if self.equipment_id:
            eq = self.equipment_id
            self.partner_id = eq.partner_id
            self.site_name = eq.site_name
            self.contact_person = eq.contact_person
            self.contact_number = eq.contact_number
            self.email = eq.email
            self.model_number = eq.model_number
            self.serial_number = eq.serial_number
            self.part_number = eq.part_number

    @api.onchange('engineer_id')
    def _onchange_engineer_id(self):
        if self.engineer_id:
            partner = self.engineer_id.partner_id
            phone = getattr(self.engineer_id, 'phone', False) or (getattr(partner, 'phone', False) if partner else False) or (getattr(partner, 'mobile', False) if partner else False)
            email = getattr(self.engineer_id, 'email', False) or (getattr(partner, 'email', False) if partner else False)
            self.engineer_contact = phone or False
            self.engineer_email = email or False
        else:
            self.engineer_contact = False
            self.engineer_email = False

    def _user_can(self, perm_name, default=True):
        user = self.env.user
        if user._is_admin() or user.has_group('base.group_system'):
            return True
        if user.custom_perm_override:
            val = getattr(user, perm_name, None)
            return bool(val if val is not None else default)
        if user.crm_job_id and hasattr(user.crm_job_id, perm_name):
            return bool(getattr(user.crm_job_id, perm_name))
        val = getattr(user, perm_name, None)
        return bool(val if val is not None else default)

    @api.model
    def get_views(self, views, options=None):
        res = super(ServiceTicket, self).get_views(views, options=options)
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            can_create = self._user_can('perm_ticket_create', False)
            can_write = self._user_can('perm_ticket_write', False)
            can_delete = self._user_can('perm_ticket_unlink', False)

            for vtype in ['form', 'list', 'tree', 'kanban']:
                if vtype in res.get('views', {}):
                    arch_str = res['views'][vtype].get('arch')
                    if arch_str:
                        doc = etree.fromstring(arch_str)
                        if not can_create:
                            doc.attrib['create'] = 'false'
                        if not can_write:
                            doc.attrib['edit'] = 'false'
                        if not can_delete:
                            doc.attrib['delete'] = 'false'
                        res['views'][vtype]['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    @api.model
    def check_access_rights(self, operation, raise_exception=True):
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            if operation == 'create' and not self._user_can('perm_ticket_create', False):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to create Service Tickets."))
                return False
            if operation == 'write' and not self._user_can('perm_ticket_write', False):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to update Service Tickets."))
                return False
            if operation == 'unlink' and not self._user_can('perm_ticket_unlink', False):
                if raise_exception:
                    raise UserError(_("Access Denied: You do not have permission to delete Service Tickets."))
                return False
        return super(ServiceTicket, self).check_access_rights(operation, raise_exception=raise_exception)

    @api.model_create_multi
    def create(self, vals_list):
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            if not self._user_can('perm_ticket_create', False):
                raise UserError(_("Access Denied: You do not have permission to create Service Tickets."))
        return super(ServiceTicket, self).create(vals_list)

    def write(self, vals):
        user = self.env.user
        if not user._is_admin() and not user.has_group('base.group_system'):
            if not self._user_can('perm_ticket_write', False):
                raise UserError(_("Access Denied: You do not have permission to update Service Tickets."))

        cid = vals.get('complaint_type_id')
        if cid:
            ct = self.env['service.ticket.complaint.type'].browse(cid)
            name_lower = (ct.name or '').strip().lower()
            if 'breakdown' in name_lower:
                vals['complaint_type'] = 'breakdown'
            elif 'pm' in name_lower:
                vals['complaint_type'] = 'pm'
            elif 'free' in name_lower:
                vals['complaint_type'] = 'free_call'
            elif 'install' in name_lower:
                vals['complaint_type'] = 'installation'
        elif vals.get('complaint_type') and not cid:
            code = vals.get('complaint_type')
            ct = self.env['service.ticket.complaint.type'].search([
                ('name', '=ilike', 'Installation' if code == 'installation' else ('PM' if code == 'pm' else ('Free Call' if code == 'free_call' else 'Breakdown')))
            ], limit=1)
            if ct:
                vals['complaint_type_id'] = ct.id

        res = super(ServiceTicket, self).write(vals)
        return res

    def unlink(self):
        for rec in self:
            user = self.env.user
            if not user._is_admin() and not user.has_group('base.group_system'):
                if not self._user_can('perm_ticket_unlink', False):
                    raise UserError(_("Access Denied: You do not have permission to delete Service Tickets."))
        return super(ServiceTicket, self).unlink()

    _sql_constraints = [
        ('ticket_id_uniq', 'unique(ticket_id)', 'The Ticket ID must be unique! This Ticket ID is already assigned to another ticket.'),
    ]

    @api.constrains('ticket_id')
    def _check_unique_ticket_id(self):
        for rec in self:
            if rec.ticket_id:
                duplicate = self.search([
                    ('ticket_id', '=', rec.ticket_id.strip()),
                    ('id', '!=', rec.id)
                ], limit=1)
                if duplicate:
                    raise ValidationError(_("Ticket ID '%s' already exists! Each service ticket must have a unique Ticket ID.") % rec.ticket_id)
            
class ServiceTicketExpenseType(models.Model):
    _name = 'service.ticket.expense.type'
    _description = 'Service Ticket Expense Type'
    _order = 'sequence, name'

    name = fields.Char(string='Expense Type', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    is_km_based = fields.Boolean(string='Calculate by KM', default=False)
    km_rate = fields.Float(string='Rate per KM (₹)', default=0.0)
    budget_limit = fields.Float(string='Limit Amount (₹)', default=0.0)
    calculation_type = fields.Selection([
        ('daily', 'Per Day'),
        ('fixed', 'Fixed (Per Visit)'),
        ('km', '-'),
    ], string='Calculation Type', default='daily')

    @api.onchange('is_km_based')
    def _onchange_is_km_based(self):
        for rec in self:
            if rec.is_km_based:
                rec.calculation_type = 'km'
                rec.budget_limit_display = '-'
                rec.km_rate_display = f"{rec.km_rate:,.2f}" if rec.km_rate else "0.00"
            else:
                if rec.calculation_type == 'km' or not rec.calculation_type:
                    rec.calculation_type = 'daily'
                rec.km_rate_display = '-'
                if rec.budget_limit:
                    suffix = " / Day" if rec.calculation_type == 'daily' else " / Visit"
                    rec.budget_limit_display = f"{rec.budget_limit:,.2f}{suffix}"
                else:
                    rec.budget_limit_display = "0.00"

    @api.onchange('calculation_type')
    def _onchange_calculation_type(self):
        for rec in self:
            if not rec.is_km_based and rec.budget_limit:
                suffix = " / Day" if rec.calculation_type == 'daily' else " / Visit"
                rec.budget_limit_display = f"{rec.budget_limit:,.2f}{suffix}"

    def write(self, vals):
        if 'is_km_based' in vals:
            if vals['is_km_based']:
                vals['calculation_type'] = 'km'
            else:
                if vals.get('calculation_type') == 'km' or not vals.get('calculation_type'):
                    vals['calculation_type'] = 'daily'
        return super().write(vals)

    def init(self):
        super().init()
        km_types = self.search([
            ('is_km_based', '=', True),
            '|',
            ('calculation_type', '=', False),
            ('calculation_type', '!=', 'km')
        ])
        if km_types:
            km_types.write({'calculation_type': 'km'})

        non_km_types = self.search([
            ('is_km_based', '=', False),
            ('calculation_type', '=', 'km')
        ])
        if non_km_types:
            non_km_types.write({'calculation_type': 'daily'})

    budget_cycle = fields.Selection([
        ('per_ticket', 'Per Visit / Ticket'),
        ('monthly', 'Monthly'),
    ], string='Reset Frequency', default='per_ticket')
    job_ids = fields.Many2many(
        'hr.job',
        'expense_type_job_rel',
        'expense_type_id',
        'job_id',
        string='Allowed Job Positions',
        help='Select one or multiple job positions allowed to claim this expense. Leave empty to allow all positions.'
    )
    active = fields.Boolean(string='Active', default=True)
    budget_limit_display = fields.Char(
        string='Limit Per Visit (₹)',
        compute='_compute_budget_limit_display',
        inverse='_inverse_budget_limit_display',
    )
    km_rate_display = fields.Char(
        string='Rate / KM (₹)',
        compute='_compute_km_rate_display',
        inverse='_inverse_km_rate_display',
    )

    @api.depends('budget_limit', 'is_km_based', 'calculation_type')
    def _compute_budget_limit_display(self):
        for rec in self:
            if rec.is_km_based:
                rec.budget_limit_display = '-'
            elif rec.budget_limit:
                suffix = " / Day" if rec.calculation_type == 'daily' else " / Visit"
                rec.budget_limit_display = f"{rec.budget_limit:,.2f}{suffix}"
            else:
                rec.budget_limit_display = "0.00"

    def _inverse_budget_limit_display(self):
        for rec in self:
            if not rec.is_km_based and rec.budget_limit_display:
                val = rec.budget_limit_display.strip()
                if val != '-':
                    clean = val.replace(',', '').replace('₹', '').replace('/ Day', '').replace('/ Visit', '').replace('/Day', '').replace('/Visit', '').strip()
                    try:
                        rec.budget_limit = float(clean)
                    except ValueError:
                        pass

    @api.depends('km_rate', 'is_km_based')
    def _compute_km_rate_display(self):
        for rec in self:
            if not rec.is_km_based:
                rec.km_rate_display = '-'
            else:
                rec.km_rate_display = f"{rec.km_rate:,.2f}" if rec.km_rate else "0.00"

    def _inverse_km_rate_display(self):
        for rec in self:
            if rec.is_km_based and rec.km_rate_display:
                val = rec.km_rate_display.strip()
                if val != '-':
                    clean = val.replace(',', '').replace('₹', '').strip()
                    try:
                        rec.km_rate = float(clean)
                    except ValueError:
                        pass

    limit_rule_ids = fields.One2many(
        'service.ticket.expense.limit.rule',
        'expense_type_id',
        string='Position Budget Rules'
    )

    def action_open_settings(self):
        self.ensure_one()
        # Clean up any leftover blank rules with no job positions selected
        empty_rules = self.limit_rule_ids.filtered(lambda r: not r.job_ids)
        if empty_rules:
            empty_rules.unlink()
        view_id = self.env.ref('custom_crm_extended.view_service_ticket_expense_type_limit_form', raise_if_not_found=False)
        return {
            'name': _('Position-Wise Budget Limits: %s') % (self.name or ''),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.expense.type',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': view_id.id if view_id else False,
            'target': 'new',
        }

    @api.model
    def _get_user_job_positions(self, user=None, job_id=None):
        user = user or self.env.user
        job_ids = set()
        if job_id:
            job_ids.add(job_id)
        if not user:
            return job_ids

        # 1. Direct crm_job_id on user
        if getattr(user, 'crm_job_id', None) and user.crm_job_id:
            job_ids.add(user.crm_job_id.id)

        # Extract genuine integer ID to avoid passing NewId to SQL domain queries
        real_uid = user._origin.id if getattr(user, '_origin', None) and user._origin.id else (user.id if isinstance(user.id, int) else False)

        if real_uid:
            # 2. Linked employee records via user_id, work_email, or name
            emps = self.env['hr.employee'].sudo().search([
                '|', '|',
                ('user_id', '=', real_uid),
                ('work_email', '=', user.email or ''),
                ('name', '=ilike', user.name or '')
            ])
            if hasattr(user, 'employee_id') and user.employee_id:
                emps |= user.employee_id.sudo()
            if hasattr(user, 'employee_ids'):
                emps |= user.employee_ids.sudo()

            for emp in emps:
                if emp.job_id:
                    job_ids.add(emp.job_id.id)
                if emp.job_title:
                    m_jobs = self.env['hr.job'].sudo().search([('name', '=ilike', emp.job_title.strip())])
                    job_ids.update(m_jobs.ids)

            # 3. Direct assignment on hr.job via stored user_ids relation
            assigned_jobs = self.env['hr.job'].sudo().search([('user_ids', 'in', [real_uid])])
            job_ids.update(assigned_jobs.ids)

            # 4. Department management manager roles
            managed_depts = self.env['hr.department'].sudo().search([
                '|', ('manager_user_id', '=', real_uid),
                ('manager_id.user_id', '=', real_uid)
            ])
            for dept in managed_depts:
                mgr_jobs = self.env['hr.job'].sudo().search([
                    ('department_id', '=', dept.id),
                    ('is_manager_role', '=', True)
                ])
                job_ids.update(mgr_jobs.ids)
                if dept.manager_id and dept.manager_id.job_id:
                    job_ids.add(dept.manager_id.job_id.id)
        return job_ids

    def get_effective_budget_limit(self, user=None, job_id=None):
        """Returns the custom limit for the given user's job position if active rule exists, else global budget_limit."""
        self.ensure_one()
        user_job_ids = self._get_user_job_positions(user=user, job_id=job_id)
        matching_rules = self.limit_rule_ids.filtered(lambda r: r.active and any(j.id in user_job_ids for j in r.job_ids))
        if matching_rules:
            return max(matching_rules.mapped('budget_limit'))
        return self.budget_limit

    def get_effective_km_rate(self, user=None, job_id=None):
        """Returns the custom rate per KM for the given user's job position if active rule exists, else global km_rate."""
        self.ensure_one()
        user_job_ids = self._get_user_job_positions(user=user, job_id=job_id)
        matching_rules = self.limit_rule_ids.filtered(lambda r: r.active and any(j.id in user_job_ids for j in r.job_ids))
        if matching_rules:
            return max(matching_rules.mapped('km_rate'))
        return self.km_rate


class ServiceTicketExpenseLimitRule(models.Model):
    _name = 'service.ticket.expense.limit.rule'
    _description = 'Position-Wise Expense Budget Limit Rule'
    _order = 'id asc'

    expense_type_id = fields.Many2one(
        'service.ticket.expense.type',
        string='Expense Type',
        required=True,
        ondelete='cascade'
    )
    is_km_based = fields.Boolean(
        related='expense_type_id.is_km_based',
        string='Calculate by KM',
        readonly=True
    )
    available_job_ids = fields.Many2many(
        'hr.job',
        compute='_compute_available_job_ids',
        string='Available Job Positions'
    )
    job_ids = fields.Many2many(
        'hr.job',
        'expense_rule_job_rel',
        'rule_id',
        'job_id',
        string='Job Positions (Multi-Select)',
        required=True,
        help='Select one or multiple job positions for this budget limit rule.'
    )
    budget_limit = fields.Float(string='Budget Limit / Visit (₹)', default=0.0)
    calculation_type = fields.Selection(
        related='expense_type_id.calculation_type',
        string='Budget Type',
        readonly=True,
    )
    km_rate = fields.Float(string='Rate / KM (₹)', default=0.0)
    dummy_dash = fields.Char(string='-', default='-', readonly=True)
    active = fields.Boolean(string='Active', default=True)

    @api.depends('expense_type_id', 'expense_type_id.job_ids')
    def _compute_available_job_ids(self):
        all_jobs = self.env['hr.job'].search([])
        for rec in self:
            if rec.expense_type_id and rec.expense_type_id.job_ids:
                rec.available_job_ids = rec.expense_type_id.job_ids
            else:
                rec.available_job_ids = all_jobs

    @api.constrains('job_ids', 'expense_type_id')
    def _check_job_ids_in_allowed(self):
        for rec in self:
            if rec.expense_type_id and rec.expense_type_id.job_ids and rec.job_ids:
                invalid_jobs = rec.job_ids - rec.expense_type_id.job_ids
                if invalid_jobs:
                    invalid_names = ", ".join(invalid_jobs.mapped('name'))
                    allowed_names = ", ".join(rec.expense_type_id.job_ids.mapped('name'))
                    raise ValidationError(
                        _("Job Position(s) '%(invalid)s' cannot be configured for Expense Type '%(type)s'.\n\n"
                          "This expense type is restricted only to Allowed Job Position(s): %(allowed)s.\n"
                          "Please select only from the allowed positions, or add '%(invalid)s' to 'Allowed Job Positions' in the main table first.")
                        % {
                            'invalid': invalid_names,
                            'type': rec.expense_type_id.name,
                            'allowed': allowed_names,
                        }
                    )

class ServiceTicketVoucherLine(models.Model):
    _name = 'service.ticket.voucher.line'
    _description = 'Service Ticket Voucher Line'
    _order = 'id desc'

    active = fields.Boolean(string='Active', default=True)
    ticket_id = fields.Many2one('service.ticket', string='Service Ticket', ondelete='cascade', required=False)
    expense_date = fields.Date(string='Date', default=fields.Date.context_today, required=True, index=True)
    user_id = fields.Many2one('res.users', string='Employee', required=False, default=lambda self: self.env.user)
    department_id = fields.Many2one('hr.department', string='Department')
    expense_type_id = fields.Many2one('service.ticket.expense.type', string='Expense Type', required=True)
    allowed_expense_type_ids = fields.Many2many(
        'service.ticket.expense.type',
        compute='_compute_allowed_expense_type_ids',
        string='Allowed Expense Types',
    )
    is_km_based = fields.Boolean(related='expense_type_id.is_km_based', string='KM Based', store=True, readonly=True)

    @api.depends('user_id')
    def _compute_allowed_expense_type_ids(self):
        all_types = self.env['service.ticket.expense.type'].search([('active', '=', True)])
        for rec in self:
            u = rec.user_id or self.env.user
            allowed = all_types.filtered(
                lambda t: not t.job_ids or any(j.id in t._get_user_job_positions(user=u) for j in t.job_ids)
            )
            rec.allowed_expense_type_ids = allowed

    @api.constrains('expense_type_id', 'user_id')
    def _check_expense_type_job_permission(self):
        for rec in self:
            if rec.expense_type_id and rec.expense_type_id.job_ids:
                u = rec.user_id or self.env.user
                u_jobs = rec.expense_type_id._get_user_job_positions(user=u)
                if not any(j.id in u_jobs for j in rec.expense_type_id.job_ids):
                    allowed_names = ", ".join(rec.expense_type_id.job_ids.mapped('name'))
                    raise ValidationError(
                        _("Expense Type '%(type)s' is restricted to Job Position(s): %(jobs)s. Employee '%(user)s' is not authorized to claim this expense.")
                        % {'type': rec.expense_type_id.name, 'jobs': allowed_names, 'user': u.name}
                    )

    @api.constrains('expense_date')
    def _check_expense_date_no_future(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.expense_date and rec.expense_date > today:
                raise ValidationError(_("Expense Date (%s) cannot be in the future.") % rec.expense_date.strftime('%d/%m/%Y'))

    @api.depends('ticket_id.engineer_id', 'ticket_id.create_uid', 'batch_id.user_id')
    def _compute_user_id(self):
        for rec in self:
            if not rec.user_id:
                rec.user_id = (rec.ticket_id.engineer_id or rec.ticket_id.create_uid) if rec.ticket_id else (rec.batch_id.user_id if rec.batch_id and rec.batch_id.user_id else self.env.user)
    total_km = fields.Float(string='Total KM')
    rate_per_km = fields.Float(string='Rate/KM (₹)')
    description = fields.Char(string='Description', placeholder='Enter description...')
    expense_date_to = fields.Date(string='To Date')
    batch_expense_dates = fields.Char(related='batch_id.expense_dates', string='Expense Date', readonly=True)
    days_count = fields.Integer(string='Days', compute='_compute_days_count', store=True)

    @api.depends('expense_date', 'expense_date_to', 'expense_type_id.calculation_type')
    def _compute_days_count(self):
        for rec in self:
            if rec.expense_type_id and rec.expense_type_id.calculation_type == 'daily' and rec.expense_date and rec.expense_date_to and rec.expense_date_to >= rec.expense_date:
                rec.days_count = (rec.expense_date_to - rec.expense_date).days + 1
            else:
                rec.days_count = 1

    currency_id = fields.Many2one('res.currency', string='Currency', compute='_compute_currency_id', store=True, readonly=False)

    @api.depends('ticket_id.currency_id', 'batch_id.currency_id')
    def _compute_currency_id(self):
        for rec in self:
            rec.currency_id = rec.ticket_id.currency_id if rec.ticket_id else (rec.batch_id.currency_id if rec.batch_id and rec.batch_id.currency_id else self.env.company.currency_id)

    amount = fields.Monetary(string='Submitted Amount', currency_field='currency_id')
    approved_amount = fields.Monetary(string='Approved Amount', currency_field='currency_id', compute='_compute_approved_amount')

    @api.depends('status', 'amount', 'allowed_budget_limit')
    def _compute_approved_amount(self):
        for rec in self:
            if rec.status in ('approved', 'partially_approved', 'paid'):
                if rec.allowed_budget_limit and rec.allowed_budget_limit > 0 and (rec.amount or 0.0) > rec.allowed_budget_limit:
                    rec.approved_amount = rec.allowed_budget_limit
                else:
                    rec.approved_amount = rec.amount or 0.0
            else:
                rec.approved_amount = 0.0
    is_over_budget = fields.Boolean(compute='_compute_budget_status', string='Is Over Budget', store=True)
    allowed_budget_limit = fields.Float(compute='_compute_budget_status', string='Allowed Limit', store=True)
    over_budget_badge_html = fields.Html(compute='_compute_budget_status', string='Budget Status', sanitize=False)

    @api.depends('amount', 'expense_type_id', 'user_id', 'is_km_based', 'days_count')
    def _compute_budget_status(self):
        for rec in self:
            if rec.expense_type_id and not rec.is_km_based and rec.user_id:
                base_limit = rec.expense_type_id.get_effective_budget_limit(user=rec.user_id)
                days = rec.days_count or 1 if rec.expense_type_id.calculation_type == 'daily' else 1
                limit = base_limit * days
                rec.allowed_budget_limit = limit
                if limit > 0 and rec.amount > limit:
                    rec.is_over_budget = True
                    rec.over_budget_badge_html = f'<span class="badge py-1 px-2" style="background:#fee2e2; color:#dc2626; border:1px solid #fca5a5; font-size:11px; font-weight:600; border-radius:4px; white-space:nowrap;" title="Exceeds allowed budget of ₹{limit:,.2f}">Max: ₹{limit:,.2f}</span>'
                else:
                    rec.is_over_budget = False
                    rec.over_budget_badge_html = False
            else:
                rec.allowed_budget_limit = 0.0
                rec.is_over_budget = False
                rec.over_budget_badge_html = False

    @api.onchange('expense_type_id', 'user_id')
    def _onchange_voucher_line_expense_type(self):
        if self.expense_type_id:
            self.is_km_based = bool(self.expense_type_id.is_km_based)
            if self.is_km_based:
                target_u = self.user_id or self.env.user
                self.rate_per_km = self.expense_type_id.get_effective_km_rate(user=target_u)
                if self.total_km and self.rate_per_km:
                    self.amount = round(self.total_km * self.rate_per_km, 2)
                elif not self.total_km:
                    self.amount = 0.0
            else:
                self.rate_per_km = 0.0
                self.total_km = 0.0
        else:
            self.is_km_based = False
            self.rate_per_km = 0.0
            self.total_km = 0.0

    @api.onchange('total_km', 'rate_per_km')
    def _onchange_voucher_line_km_calc(self):
        if self.is_km_based:
            if not self.rate_per_km and self.expense_type_id:
                target_u = self.user_id or self.env.user
                self.rate_per_km = self.expense_type_id.get_effective_km_rate(user=target_u)
            if self.total_km and self.rate_per_km:
                self.amount = round(self.total_km * self.rate_per_km, 2)
            elif not self.total_km:
                self.amount = 0.0
    bill_file = fields.Binary(string='Upload Bill', required=False)
    bill_filename = fields.Char(string='File Name')
    bill_attachment_ids = fields.Many2many(
        'ir.attachment',
        'service_ticket_voucher_line_attachment_rel',
        'line_id',
        'attachment_id',
        string='Bills & Receipts',
    )
    bill_count = fields.Integer(compute='_compute_bill_count', string='Bills', store=True)

    @api.depends('bill_file', 'bill_attachment_ids')
    def _compute_bill_count(self):
        for rec in self:
            cnt = len(rec.bill_attachment_ids)
            if not cnt and rec.bill_file:
                cnt = 1
            rec.bill_count = cnt

    bill_preview = fields.Binary(related='bill_file', string='Bill Preview', readonly=True)
    bill_preview_html = fields.Html(compute='_compute_bill_preview_html', string='Bill Preview HTML', sanitize=False)

    @api.depends('bill_file', 'bill_filename', 'bill_attachment_ids')
    def _compute_bill_preview_html(self):
        import io, base64, csv
        try:
            import openpyxl
            has_openpyxl = True
        except ImportError:
            has_openpyxl = False

        for rec in self:
            items = []
            seen_names = set()
            rec_clean = rec.sudo().with_context(bin_size=False)

            # 1. Gather all attachments from Many2many (using bin_size=False to ensure full filestore binary access)
            line_atts = rec_clean.bill_attachment_ids
            if line_atts:
                for att in line_atts.sudo().with_context(bin_size=False):
                    fname = att.name or 'Receipt'
                    seen_names.add(fname.lower())
                    ext = fname.lower().split('.')[-1] if '.' in fname else ''
                    raw_b = getattr(att, 'raw', None)
                    b64_val = False

                    # Ensure we have true bytes (bypass bin_size human-readable string like '15.2 Kb')
                    if raw_b and isinstance(raw_b, bytes) and not (len(raw_b) < 30 and (b'Kb' in raw_b or b'bytes' in raw_b or b'Mb' in raw_b)):
                        b64_val = base64.b64encode(raw_b).decode('ascii')
                    elif att.datas:
                        d = att.datas
                        if isinstance(d, bytes):
                            d_str = d.decode('ascii', errors='ignore')
                        else:
                            d_str = str(d)
                        if not ('Kb' in d_str or 'bytes' in d_str or 'Mb' in d_str):
                            b64_val = d_str
                            try:
                                raw_b = base64.b64decode(b64_val)
                            except Exception:
                                raw_b = b64_val.encode('latin-1', errors='ignore')

                    items.append({
                        'name': fname,
                        'ext': ext,
                        'raw_data': b64_val,
                        'raw_bytes': raw_b,
                        'url': f"/web/content/{att.id}?download=false",
                        'download_url': f"/web/content/{att.id}?download=true",
                    })

            # 2. Also gather Binary bill_file (if present and not duplicated)
            if rec_clean.bill_file:
                fname = rec_clean.bill_filename or 'Receipt'
                if fname.lower() not in seen_names:
                    ext = fname.lower().split('.')[-1] if '.' in fname else ''
                    bf = rec_clean.bill_file
                    bf_str = bf.decode('ascii', errors='ignore') if isinstance(bf, bytes) else str(bf)
                    bf_bytes = False
                    if not ('Kb' in bf_str or 'bytes' in bf_str or 'Mb' in bf_str):
                        try:
                            bf_bytes = base64.b64decode(bf_str)
                        except Exception:
                            bf_bytes = False

                    items.append({
                        'name': fname,
                        'ext': ext,
                        'raw_data': bf_str,
                        'raw_bytes': bf_bytes,
                        'url': f"/web/content?model=service.ticket.voucher.line&id={rec.id}&field=bill_file&filename={fname}&download=false",
                        'download_url': f"/web/content?model=service.ticket.voucher.line&id={rec.id}&field=bill_file&filename={fname}&download=true",
                    })

            if not items:
                rec.bill_preview_html = '''
                    <div class="d-flex flex-column align-items-center justify-content-center w-100 text-center" style="height: 58vh; min-height: 320px;">
                        <div class="d-flex flex-column align-items-center justify-content-center p-4">
                            <i class="fa fa-file-o mb-3" style="font-size: 52px; color: #adb5bd;"></i>
                            <h5 class="fw-bold text-secondary mb-1">No Bill Attachments</h5>
                            <p class="text-muted small mb-0">No document or receipt was uploaded for this expense line.</p>
                        </div>
                    </div>
                '''
                continue

            total_bills = len(items)
            slides_html = []
            tab_labels_html = []
            tab_radios_html = []
            css_rules = []

            for idx, itm in enumerate(items):
                ext = itm['ext']
                name = itm['name']
                url = itm['url']
                download_url = itm['download_url']
                raw_b64 = itm.get('raw_data')

                # Identify format & styling
                if ext in ('png', 'jpg', 'jpeg', 'webp', 'gif', 'svg', 'bmp'):
                    icon_cls = "fa fa-file-image-o text-primary"
                    badge_cls = "bg-primary"
                    type_label = "Image"
                elif ext == 'pdf':
                    icon_cls = "fa fa-file-pdf-o text-danger"
                    badge_cls = "bg-danger"
                    type_label = "PDF Document"
                elif ext in ('xlsx', 'xls'):
                    icon_cls = "fa fa-file-excel-o text-success"
                    badge_cls = "bg-success"
                    type_label = "Excel Sheet"
                elif ext in ('csv', 'tsv'):
                    icon_cls = "fa fa-table text-info"
                    badge_cls = "bg-info text-dark"
                    type_label = "CSV Data"
                elif ext in ('doc', 'docx'):
                    icon_cls = "fa fa-file-word-o text-primary"
                    badge_cls = "bg-primary"
                    type_label = "Word Document"
                elif ext in ('txt', 'log'):
                    icon_cls = "fa fa-file-text-o text-secondary"
                    badge_cls = "bg-secondary"
                    type_label = "Text File"
                elif ext in ('zip', 'rar', '7z'):
                    icon_cls = "fa fa-file-archive-o text-warning"
                    badge_cls = "bg-warning text-dark"
                    type_label = "Archive"
                else:
                    icon_cls = "fa fa-file-o text-secondary"
                    badge_cls = "bg-secondary"
                    type_label = ext.upper() if ext else "File"

                # Render format-specific preview
                if ext in ('png', 'jpg', 'jpeg', 'webp', 'gif', 'svg', 'bmp'):
                    body_html = f'''
                        <div class="text-center p-2 bg-white rounded border" style="max-height: 72vh; overflow: auto;">
                            <img src="{url}" class="img-fluid rounded" style="max-height: 70vh; max-width: 100%; object-fit: contain; box-shadow: 0 2px 8px rgba(0,0,0,0.08);" alt="{name}"/>
                        </div>
                    '''
                elif ext == 'pdf':
                    body_html = f'''
                        <div style="width: 100%; height: 78vh; border: none; overflow: hidden; background: #525659;">
                            <iframe src="{url}#toolbar=1" style="width: 100%; height: 100%; border: none; display: block;" title="{name}"></iframe>
                        </div>
                    '''
                elif ext in ('xlsx', 'xls', 'csv'):
                    table_html = False
                    import io, base64, zipfile, csv
                    import xml.etree.ElementTree as ET

                    raw_bytes = itm.get('raw_bytes') or b''
                    if not raw_bytes and raw_b64:
                        try:
                            if isinstance(raw_b64, bytes):
                                raw_bytes = raw_b64 if raw_b64.startswith(b'PK') else base64.b64decode(raw_b64)
                            elif isinstance(raw_b64, str):
                                raw_bytes = base64.b64decode(raw_b64)
                        except Exception:
                            try:
                                raw_bytes = raw_b64 if isinstance(raw_b64, bytes) else raw_b64.encode('utf-8', errors='ignore')
                            except Exception:
                                raw_bytes = b''

                    parsed_sheets = []

                    # 1. Parse CSV
                    if ext == 'csv' and raw_bytes:
                        try:
                            try:
                                text_data = raw_bytes.decode('utf-8-sig', errors='replace')
                            except Exception:
                                text_data = raw_bytes.decode('latin-1', errors='replace')
                            csv_reader = csv.reader(io.StringIO(text_data))
                            csv_rows = [row for row in csv_reader if any(c.strip() for c in row)]
                            if csv_rows:
                                parsed_sheets.append({'name': 'CSV Data', 'rows': csv_rows[:250]})
                        except Exception:
                            pass

                    # 2. Try openpyxl first (preserves exact cell columns and empty cell positions)
                    if not parsed_sheets and raw_bytes:
                        try:
                            import openpyxl
                            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
                            for sname in wb.sheetnames:
                                sheet = wb[sname]
                                s_rows = []
                                for row in sheet.iter_rows(values_only=True):
                                    if any(val is not None and str(val).strip() != '' for val in row):
                                        s_rows.append([str(val) if val is not None else '' for val in row])
                                    if len(s_rows) >= 250:
                                        break
                                if s_rows:
                                    parsed_sheets.append({'name': sname, 'rows': s_rows})
                        except Exception:
                            pass

                    # 3. Built-in universal ZIP + XML parser (with strict coordinate-based cell positioning)
                    if not parsed_sheets and raw_bytes and raw_bytes.startswith(b'PK'):
                        try:
                            import re
                            def _col_to_index(col_letters):
                                c_idx = 0
                                for ch in col_letters.upper():
                                    if 'A' <= ch <= 'Z':
                                        c_idx = c_idx * 26 + (ord(ch) - ord('A') + 1)
                                return c_idx - 1

                            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as z:
                                shared_strings = []
                                if 'xl/sharedStrings.xml' in z.namelist():
                                    sst_tree = ET.fromstring(z.read('xl/sharedStrings.xml'))
                                    for si_node in sst_tree.iter():
                                        if si_node.tag.endswith('}si') or si_node.tag == 'si':
                                            text_parts = [t.text for t in si_node.iter() if (t.tag.endswith('}t') or t.tag == 't') and t.text]
                                            shared_strings.append(''.join(text_parts))

                                sheet_files = [n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]
                                sheet_files.sort()
                                for s_idx, sf in enumerate(sheet_files):
                                    sheet_tree = ET.fromstring(z.read(sf))
                                    s_rows = []
                                    for row_el in sheet_tree.iter():
                                        if row_el.tag.endswith('}row') or row_el.tag == 'row':
                                            cell_dict = {}
                                            max_col = 0
                                            for c_el in row_el.iter():
                                                if c_el.tag.endswith('}c') or c_el.tag == 'c':
                                                    cell_ref = c_el.get('r', '')
                                                    match = re.match(r'([A-Za-z]+)(\d+)', cell_ref)
                                                    col_pos = _col_to_index(match.group(1)) if match else len(cell_dict)
                                                    max_col = max(max_col, col_pos + 1)

                                                    c_type = c_el.get('t')
                                                    val = ''
                                                    for child in c_el:
                                                        if child.tag.endswith('}v') or child.tag == 'v':
                                                            raw_v = child.text or ''
                                                            if c_type == 's' and raw_v.isdigit():
                                                                idx = int(raw_v)
                                                                val = shared_strings[idx] if idx < len(shared_strings) else raw_v
                                                            else:
                                                                val = raw_v
                                                        elif child.tag.endswith('}t') or child.tag == 't':
                                                            val = child.text or ''
                                                    cell_dict[col_pos] = val

                                            if cell_dict and any(str(v).strip() for v in cell_dict.values()):
                                                row_array = [cell_dict.get(c_i, '') for c_i in range(max_col)]
                                                s_rows.append(row_array)
                                            if len(s_rows) >= 250:
                                                break
                                    if s_rows:
                                        total_cols = max(len(r) for r in s_rows)
                                        for r in s_rows:
                                            if len(r) < total_cols:
                                                r.extend([''] * (total_cols - len(r)))
                                        parsed_sheets.append({'name': f'Sheet {s_idx + 1}', 'rows': s_rows})
                        except Exception:
                            pass

                    # 4. Fallback to equipment.master
                    if not parsed_sheets and (raw_bytes or raw_b64):
                        try:
                            em_res = self.env['equipment.master'].sudo().action_get_invoice_preview_content(
                                raw_b64=base64.b64encode(raw_bytes).decode('ascii') if raw_bytes else raw_b64,
                                filename=name
                            )
                            if em_res and em_res.get('type') == 'excel_content' and em_res.get('sheets'):
                                for sh in em_res['sheets']:
                                    if sh.get('rows'):
                                        parsed_sheets.append({'name': sh.get('name', 'Sheet'), 'rows': sh['rows']})
                        except Exception:
                            pass

                    # 5. Build full spreadsheet table matching UniversalAttachmentPreviewDialog exactly (Screenshot 2 layout)
                    if parsed_sheets:
                        total_sheets = len(parsed_sheets)
                        main_sheet = parsed_sheets[0]
                        rows = main_sheet['rows']
                        col_count = max(len(r) for r in rows) if rows else 0

                        table_html = f'''
                            <div class="w-100 p-2 p-md-3 d-flex flex-column" style="height: 76vh; box-sizing: border-box; overflow: hidden; background: #ffffff;">
                                <div class="card shadow-sm border-0 bg-white p-3 my-1 d-flex flex-column flex-grow-1" style="border-radius: 10px; overflow: hidden;">
                                    <!-- Header Card matching Service Report / Equipment Preview -->
                                    <div class="border-bottom pb-2 mb-2 d-flex align-items-center justify-content-between flex-shrink-0">
                                        <div class="d-flex align-items-center gap-3">
                                            <div class="d-flex align-items-center justify-content-center rounded" style="width: 38px; height: 38px; background: #e6f4ea; color: #137333;">
                                                <i class="fa fa-file-excel-o fs-5"></i>
                                            </div>
                                            <div>
                                                <h6 class="fw-bold mb-0 text-dark">{name}</h6>
                                                <small class="text-muted">{total_sheets} Sheet(s) Available</small>
                                            </div>
                                        </div>
                                        <span class="badge px-3 py-1 fw-semibold" style="background-color: #137333 !important; color: #ffffff !important; border-radius: 6px; font-size: 11px; letter-spacing: 0.5px;">
                                            EXCEL
                                        </span>
                                    </div>

                                    <!-- Tabs for sheets -->
                                    <ul class="nav nav-tabs mb-2 flex-shrink-0" style="border-bottom: 1.5px solid #dee2e6;">
                        '''

                        for s_i, sheet in enumerate(parsed_sheets):
                            active_style = 'color: #137333; font-weight: 700; border-bottom: 2.5px solid #137333; background: #ffffff;' if s_i == 0 else 'color: #6c757d; font-weight: 500;'
                            table_html += f'''
                                <li class="nav-item">
                                    <a class="nav-link py-1 px-3 small border-0" style="{active_style} cursor: default;">
                                        <i class="fa fa-table me-1"></i>{sheet["name"]}
                                    </a>
                                </li>
                            '''

                        table_html += '''
                                    </ul>

                                    <!-- Clean Spreadsheet Table Container with Sticky Header & Row Numbers -->
                                    <div class="table-responsive border rounded flex-grow-1" style="overflow-y: auto; overflow-x: auto; background: #fafafa; max-height: 62vh;">
                                        <table class="table table-bordered table-sm table-hover mb-0 text-dark align-middle" style="font-size: 13px; border-collapse: separate; border-spacing: 0;">
                        '''

                        if rows:
                            # Header Row
                            table_html += '<thead class="table-light sticky-top" style="z-index: 2; position: sticky; top: 0; background: #f8f9fa;"><tr>'
                            table_html += '<th class="text-center bg-light text-muted" style="width: 50px; min-width: 50px; border-color: #dee2e6; border-right: 1px solid #dee2e6; font-size: 12px; font-weight: 600;">#</th>'
                            for c_idx, col in enumerate(rows[0]):
                                val_esc = (col or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                                table_html += f'<th class="fw-semibold text-nowrap px-3 py-2 bg-light border-bottom border-end text-dark" style="border-color: #dee2e6; font-size: 13px; letter-spacing: 0.2px;">{val_esc}</th>'
                            table_html += '</tr></thead>'

                            # Data Rows
                            table_html += '<tbody style="background: #ffffff;">'
                            for r_i, row in enumerate(rows[1:]):
                                table_html += '<tr>'
                                table_html += f'<td class="text-center text-muted small bg-light border-end border-bottom" style="width: 50px; min-width: 50px; border-color: #dee2e6;">{r_i + 1}</td>'
                                for col in row:
                                    val_esc = (col or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                                    table_html += f'<td class="px-3 py-2 text-nowrap border-end border-bottom text-dark" style="border-color: #dee2e6; font-size: 13px;">{val_esc}</td>'
                                table_html += '</tr>'
                            if len(rows) >= 250:
                                table_html += f'<tr><td colspan="{col_count + 1}" class="text-center text-muted py-2 bg-light fst-italic">... Showing first 250 rows (Download file to view full sheet) ...</td></tr>'
                            table_html += '</tbody>'

                        table_html += '''
                                        </table>
                                    </div>
                                </div>
                            </div>
                        '''

                    if table_html:
                        body_html = table_html
                    else:
                        body_html = f'''
                            <div class="d-flex flex-column align-items-center justify-content-center p-5 bg-white rounded border text-center shadow-sm" style="min-height: 250px;">
                                <i class="fa fa-file-excel-o text-success mb-3" style="font-size: 56px;"></i>
                                <h5 class="fw-bold mb-1 text-dark">{name}</h5>
                                <p class="text-muted small mb-3">Microsoft Excel Spreadsheet</p>
                                <a href="{download_url}" class="btn btn-success px-4 py-2 shadow-sm d-inline-flex align-items-center gap-2" download>
                                    <i class="fa fa-download"></i> Download Excel Sheet
                                </a>
                            </div>
                        '''
                elif ext in ('csv', 'tsv') and raw_b64:
                    table_html = False
                    try:
                        file_bytes = base64.b64decode(raw_b64)
                        text = file_bytes.decode('utf-8', errors='replace')
                        delimiter = '\t' if ext == 'tsv' else ','
                        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
                        rows = list(reader)
                        if rows:
                            table_html = '<div class="table-responsive" style="max-height: 68vh; overflow: auto; border: 1px solid #dee2e6; border-radius: 4px; background: #ffffff;">'
                            table_html += '<table class="table table-sm table-bordered table-striped table-hover mb-0" style="font-size: 12px;">'
                            col_count = max(len(r) for r in rows[:100]) if rows else 0
                            for r_idx, row in enumerate(rows[:100]):
                                if not any(row):
                                    continue
                                table_html += '<tr>'
                                for cell in row:
                                    if r_idx == 0:
                                        table_html += f'<th class="table-light text-nowrap fw-bold" style="position: sticky; top: 0; background: #f1f3f5; z-index: 2; border-bottom: 2px solid #dee2e6;">{cell}</th>'
                                    else:
                                        table_html += f'<td class="text-nowrap">{cell}</td>'
                                table_html += '</tr>'
                            if len(rows) > 100:
                                table_html += f'<tr><td colspan="{col_count}" class="text-center text-muted fst-italic py-2 bg-light">... Showing first 100 rows of {len(rows)} ...</td></tr>'
                            table_html += '</table></div>'
                    except Exception:
                        table_html = False

                    if table_html:
                        body_html = table_html
                    else:
                        body_html = f'''
                            <div class="d-flex flex-column align-items-center justify-content-center p-5 bg-white rounded border text-center shadow-sm" style="min-height: 250px;">
                                <i class="fa fa-table text-info mb-3" style="font-size: 56px;"></i>
                                <h5 class="fw-bold mb-1 text-dark">{name}</h5>
                                <a href="{download_url}" class="btn btn-primary px-4 py-2 shadow-sm d-inline-flex align-items-center gap-2" download>
                                    <i class="fa fa-download"></i> Download CSV
                                </a>
                            </div>
                        '''
                elif ext in ('txt', 'log') and raw_b64:
                    try:
                        file_bytes = base64.b64decode(raw_b64)
                        text = file_bytes.decode('utf-8', errors='replace')
                        body_html = f'<pre style="max-height: 68vh; overflow: auto; background: #f8f9fa; padding: 14px; border: 1px solid #dee2e6; border-radius: 4px; font-size: 12px; text-align: left; white-space: pre-wrap;">{text[:50000]}</pre>'
                    except Exception:
                        body_html = f'<div class="p-4 text-center text-muted"><p>Unable to read text.</p><a href="{download_url}" class="btn btn-primary" download>Download</a></div>'
                else:
                    body_html = f'''
                        <div class="d-flex flex-column align-items-center justify-content-center p-5 bg-white rounded border text-center shadow-sm" style="min-height: 250px;">
                            <i class="{icon_cls} mb-3" style="font-size: 56px;"></i>
                            <h5 class="fw-bold mb-1 text-dark">{name}</h5>
                            <p class="text-muted small mb-3">{type_label} Document</p>
                            <a href="{download_url}" class="btn btn-primary px-4 py-2 shadow-sm d-inline-flex align-items-center gap-2" download>
                                <i class="fa fa-download"></i> Download File
                            </a>
                        </div>
                    '''

                # Tab radio & label for pure CSS multi-bill switching
                checked_attr = "checked" if idx == 0 else ""
                tab_radios_html.append(f'<input type="radio" name="crm_bill_rad_{rec.id}" id="crm_bill_rad_{rec.id}_{idx}" class="d-none crm-bill-radio-box" {checked_attr}/>')

                short_name = name if len(name) <= 24 else (name[:21] + '...')
                tab_labels_html.append(f'''
                    <label for="crm_bill_rad_{rec.id}_{idx}" class="btn btn-sm btn-outline-primary crm-bill-tab-item text-nowrap">
                        <i class="{icon_cls} me-1"></i>{idx + 1}. {short_name}
                    </label>
                ''')

                slides_html.append(f'''
                    <div id="crm_bill_slide_{rec.id}_{idx}" class="crm-bill-slide-box">
                        {body_html}
                    </div>
                ''')

                css_rules.append(f'''
                    #crm_bill_rad_{rec.id}_{idx}:checked ~ .crm-bill-slides-container #crm_bill_slide_{rec.id}_{idx} {{
                        display: block !important;
                    }}
                    #crm_bill_rad_{rec.id}_{idx}:checked ~ .crm-bill-tabs-strip label[for="crm_bill_rad_{rec.id}_{idx}"] {{
                        background-color: #0b3d91 !important;
                        border-color: #0b3d91 !important;
                        color: #ffffff !important;
                    }}
                ''')

            # Build full preview widget HTML
            tabs_bar = ""
            if total_bills > 1:
                tabs_bar = f'''
                    <div class="crm-bill-tabs-strip d-flex align-items-center gap-2 p-2 mb-2 bg-white rounded border shadow-sm overflow-auto">
                        <span class="fw-bold small text-nowrap px-1" style="color: #0b3d91;">
                            <i class="fa fa-files-o me-1"></i>Attached Bills ({total_bills}):
                        </span>
                        {"".join(tab_labels_html)}
                    </div>
                '''

            rec.bill_preview_html = f'''
                <div class="bill-preview-wrapper p-0 m-0" style="width: 100%;">
                    <style>
                        .crm-bill-radio-box {{ display: none !important; }}
                        .crm-bill-slide-box {{ display: none; width: 100%; }}
                        .crm-bill-slide-box:first-child {{ display: block; }}
                        .crm-bill-tab-item {{
                            border-color: #0b3d91 !important;
                            color: #0b3d91 !important;
                            font-size: 12px !important;
                            padding: 4px 10px !important;
                        }}
                        {"".join(css_rules)}
                    </style>
                    {"".join(tab_radios_html)}
                    {tabs_bar}
                    <div class="crm-bill-slides-container p-0 m-0" style="width: 100%;">
                        {"".join(slides_html)}
                    </div>
                </div>
            '''
    status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('partially_approved', 'Partially Approved'),
        ('approved', 'Approved'),
        ('partially_paid', 'Partially Paid'),
        ('paid', 'Paid'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft', required=True)

    display_status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('partially_approved', 'Partially Approved'),
        ('approved', 'Approved'),
        ('partially_paid', 'Partially Paid'),
        ('paid', 'Paid'),
        ('paid_recovery', 'Paid (Recovery)'),
        ('paid_recovered', 'Paid (Recovered)'),
        ('rejected', 'Rejected'),
    ], string='Status', compute='_compute_display_status', store=True)

    net_paid_amount = fields.Monetary(
        string='Net Paid',
        currency_field='currency_id',
        compute='_compute_net_paid_amount',
        store=True,
    )

    recovery_deduction = fields.Monetary(string='Recovery Adjusted', currency_field='currency_id', default=0.0)

    @api.depends('status', 'recovery_status')
    def _compute_display_status(self):
        for rec in self:
            if rec.status in ('paid', 'partially_paid'):
                if rec.recovery_status == 'pending':
                    rec.display_status = 'paid_recovery'
                elif rec.recovery_status == 'recovered':
                    rec.display_status = 'paid_recovered'
                else:
                    rec.display_status = rec.status
            else:
                rec.display_status = rec.status

    @api.depends('approved_amount', 'amount', 'status', 'amount_to_recover', 'amount_recovered', 'recovery_deduction')
    def _compute_net_paid_amount(self):
        for rec in self:
            if rec.status in ('paid', 'partially_paid'):
                base = rec.approved_amount if rec.approved_amount else (rec.amount or 0.0)
                excess = rec.amount_to_recover or 0.0
                deducted = rec.recovery_deduction or 0.0
                rec.net_paid_amount = max(0.0, base - excess - deducted)
            else:
                rec.net_paid_amount = 0.0

    voucher_status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('partially_approved', 'Partially Approved'),
        ('approved', 'Approved'),
        ('partially_paid', 'Partially Paid'),
        ('paid', 'Paid'),
        ('rejected', 'Rejected'),
    ], string='Voucher Status', compute='_compute_voucher_status')

    @api.depends('batch_id.status', 'status')
    def _compute_voucher_status(self):
        for rec in self:
            if rec.batch_id:
                rec.voucher_status = rec.batch_id.status
            else:
                rec.voucher_status = rec.status

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None, *args, **kwargs):
        """Draft voucher lines are private to the employee/creator."""
        if self.env.su:
            return super(ServiceTicketVoucherLine, self)._search(domain, offset=offset, limit=limit, order=order, *args, **kwargs)
        user = self.env.user
        extra_domain = [
            '|',
            ('user_id', '=', user.id),
            '|',
            ('submitted_by_user_id', '=', user.id),
            ('status', '!=', 'draft'),
        ]
        domain = expression.AND([domain or [], extra_domain])
        return super(ServiceTicketVoucherLine, self)._search(domain, offset=offset, limit=limit, order=order, *args, **kwargs)

    batch_id = fields.Many2one('service.ticket.voucher.batch', string='Submission Batch', ondelete='cascade', index=True)
    voucher_id = fields.Char(related='batch_id.name', string='Voucher ID', store=True, readonly=True)
    name = fields.Char(related='voucher_id', string='Voucher ID', readonly=True)
    batch_key = fields.Char(string='Batch Key', index=True)
    submitted_by_user_id = fields.Many2one(
        'res.users',
        string='Submitted By',
        compute='_compute_submitted_by_user_id',
        store=True,
        readonly=False,
    )
    

    @api.depends('create_uid', 'user_id')
    def _compute_submitted_by_user_id(self):
        for rec in self:
            if not rec.submitted_by_user_id or rec.submitted_by_user_id.id == 1:
                rec.submitted_by_user_id = rec.create_uid if rec.create_uid and rec.create_uid.id != 1 else rec.user_id

    other_employee_names = fields.Char(
        string='Other Employees',
        compute='_compute_other_employee_names',
        store=True,
        readonly=False,
    )

    @api.depends('batch_id.other_employee_names', 'batch_id.submitted_by_user_id', 'batch_id.line_ids.user_id.name', 'user_id')
    def _compute_other_employee_names(self):
        for rec in self:
            if rec.batch_id:
                rec.other_employee_names = rec.batch_id.other_employee_names or ""
            elif not rec.other_employee_names:
                rec.other_employee_names = ""
    ticket_voucher_line_ids = fields.Many2many(
        'service.ticket.voucher.line',
        compute='_compute_ticket_voucher_line_ids',
        string='Voucher Expenses',
    )
    voucher_employee_names = fields.Char(compute='_compute_voucher_employee_names', string='Employees', readonly=True)
    has_selected_recoverable_lines = fields.Boolean(
        string='Has Selected Lines for Recovery',
        compute='_compute_has_selected_recoverable_lines',
    )

    @api.depends('ticket_voucher_line_ids.is_selected_for_recovery', 'ticket_voucher_line_ids.status', 'ticket_voucher_line_ids.recovery_status', 'batch_id.has_selected_recoverable_lines', 'is_selected_for_recovery', 'status', 'recovery_status')
    def _compute_has_selected_recoverable_lines(self):
        for rec in self:
            if rec.batch_id:
                rec.has_selected_recoverable_lines = rec.batch_id.has_selected_recoverable_lines
            else:
                lines = rec.ticket_voucher_line_ids or rec
                rec.has_selected_recoverable_lines = any(
                    l.is_selected_for_recovery and l.status in ('paid', 'partially_paid') and l.recovery_status == 'none'
                    for l in lines
                )

    @api.depends('ticket_id.voucher_employee_names', 'batch_id.all_employee_names')
    def _compute_voucher_employee_names(self):
        for rec in self:
            rec.voucher_employee_names = (rec.ticket_id.voucher_employee_names if rec.ticket_id else (rec.batch_id.all_employee_names if rec.batch_id else '')) or ''

    @api.depends('batch_id', 'batch_id.line_ids', 'voucher_id', 'ticket_id')
    def _compute_ticket_voucher_line_ids(self):
        for rec in self:
            if rec.batch_id and rec.batch_id.line_ids:
                rec.ticket_voucher_line_ids = rec.batch_id.line_ids
            elif rec.voucher_id:
                rec.ticket_voucher_line_ids = self.search([
                    ('ticket_id', '=', rec.ticket_id.id),
                    ('voucher_id', '=', rec.voucher_id),
                    ('status', '!=', 'draft'),
                ])
            else:
                rec.ticket_voucher_line_ids = rec

    def action_submit_line(self): 
        """Submit this single draft voucher line."""
        for rec in self:
            if rec.status == 'draft':
                dept_approver = rec.ticket_id._get_voucher_approver_for_employee(rec.user_id) if rec.ticket_id else self.env['service.ticket']._get_voucher_approver_for_employee(rec.user_id)
                approver_uid = dept_approver.id if dept_approver else 2
                today_str = fields.Date.today().strftime('%d/%m/%Y')
                batch_name = (
                    self.env['ir.sequence'].next_by_code('shared.voucher.seq')
                    or self.env['ir.sequence'].next_by_code('service.ticket.voucher.seq')
                    or f"VCH/{rec.ticket_id.ticket_id or rec.ticket_id.name}/{today_str}"
                )
                batch_rec = self.env['service.ticket.voucher.batch'].create({
                    'ticket_id': rec.ticket_id.id,
                    'user_id': rec.user_id.id,
                    'submitted_by_user_id': self.env.user.id if self.env.user and self.env.user.id != 1 else (rec.user_id.id or 2),
                    'expense_manager_id': approver_uid,
                    'other_employee_names': rec.other_employee_names or '',
                    'all_employee_names': rec.user_id.name or '',
                    'name': batch_name,
                })
                rec.write({
                    'status': 'submitted',
                    'batch_id': batch_rec.id,
                    'expense_manager_id': approver_uid,
                })
        return True

    def action_open_batch_detail(self):
        self.ensure_one()
        domain = [('batch_id', '=', self.batch_id.id)] if self.batch_id else [('id', '=', self.id)]
        return {
            'name': _('Expense Details - %s') % (self.user_id.name or 'Employee'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.line',
            'view_mode': 'list,form',
            'view_id': self.env.ref('custom_crm_extended.view_service_ticket_voucher_line_detail_tree').id,
            'domain': domain,
            'target': 'current',
        }

    expense_manager_id = fields.Many2one(
        'res.users',
        string='Approver',
        compute='_compute_expense_manager_id',
        store=True,
        readonly=False,
    )

    @api.depends('batch_id.expense_manager_id', 'user_id')
    def _compute_expense_manager_id(self):
        for rec in self:
            if rec.batch_id and rec.batch_id.expense_manager_id:
                rec.expense_manager_id = rec.batch_id.expense_manager_id
            elif rec.user_id:
                approver = self.env['service.ticket']._get_voucher_approver_for_employee(rec.user_id)
                rec.expense_manager_id = approver.id if approver else False
    reject_reason = fields.Char(string='Rejection Reason')
    display_reject_reason_trimmed = fields.Char(string='Reject Reason', compute='_compute_display_reject_reason_trimmed')

    @api.depends('recovery_reason', 'reject_reason')
    def _compute_display_reject_reason_trimmed(self):
        for rec in self:
            raw = (rec.recovery_reason or rec.reject_reason or '').strip()
            if raw:
                clean = " ".join(raw.split())
                rec.display_reject_reason_trimmed = (clean[:25] + '...') if len(clean) > 25 else clean
            else:
                rec.display_reject_reason_trimmed = ''
    amount_to_recover = fields.Monetary(
        string='Excess to Recover',
        currency_field='currency_id',
        default=0.0,
    )
    amount_recovered = fields.Monetary(
        string='Amount Recovered',
        currency_field='currency_id',
        default=0.0,
    )
    recovery_balance = fields.Monetary(
        string='Pending Recovery',
        currency_field='currency_id',
        compute='_compute_recovery_balance',
        store=True,
    )
    recovery_status = fields.Selection([
        ('none', 'Normal'),
        ('pending', 'Recovery Pending'),
        ('recovered', 'Recovered'),
    ], string='Recovery Status', compute='_compute_recovery_balance', store=True, default='none')
    recovery_reason = fields.Text(string='Recovery Remark / Reason')
    recovery_badge_html = fields.Html(
        string='Recovery Status',
        compute='_compute_recovery_balance',
        sanitize=False,
    )
    recovery_settlement_ids = fields.One2many(
        'service.ticket.voucher.recovery.settlement',
        'voucher_line_id',
        string='Recovery Settlements',
    )
    is_selected_for_recovery = fields.Boolean(string='Select for Recovery', default=False)

    @api.depends('amount_to_recover', 'amount_recovered')
    def _compute_recovery_balance(self):
        for rec in self:
            to_rec = rec.amount_to_recover or 0.0
            recov = rec.amount_recovered or 0.0
            diff = max(0.0, to_rec - recov)
            rec.recovery_balance = diff
            if to_rec <= 0.0:
                rec.recovery_status = 'none'
                rec.recovery_badge_html = False
            elif diff > 0.0:
                rec.recovery_status = 'pending'
                rec.recovery_badge_html = f'<span class="badge py-1 px-2" style="background:#fee2e2; color:#b91c1c; border:1px solid #f87171; font-size:11px; font-weight:600; border-radius:4px; white-space:nowrap;" title="{rec.recovery_reason or "Excess Payment"}">⚠️ Excess: ₹{diff:,.2f}</span>'
            else:
                rec.recovery_status = 'recovered'
                rec.recovery_badge_html = f'<span class="badge py-1 px-2" style="background:#dcfce7; color:#15803d; border:1px solid #86efac; font-size:11px; font-weight:600; border-radius:4px; white-space:nowrap;">✅ Recovered: ₹{to_rec:,.2f}</span>'

    def _check_voucher_approval_access(self):
        user = self.env.user
        all_companies = self.env['res.company'].sudo().search([])
        global_mgr_ids = all_companies.mapped('crm_authorized_expense_manager_ids').ids
        is_admin_or_global = user._is_admin() or user.has_group('base.group_system') or (user.id in (1, 2)) or (user.id in global_mgr_ids)

        for rec in self:
            is_own = (rec.user_id.id == user.id or (rec.submitted_by_user_id and rec.submitted_by_user_id.id == user.id))
            if is_own and not (user._is_admin() or user.has_group('base.group_system') or user.id in (1, 2)):
                raise ValidationError(_("Access Denied: You cannot approve your own expense voucher. It must be approved by a Global Expense Manager or Administrator."))

            if is_admin_or_global:
                continue

            if (rec.expense_manager_id and rec.expense_manager_id.id == user.id) or (rec.batch_id and rec.batch_id.expense_manager_id and rec.batch_id.expense_manager_id.id == user.id):
                continue

            managed_depts = self.env['hr.department'].sudo().search([
                ('voucher_approval_active', '=', True),
                '|',
                ('voucher_manager_id', '=', user.id),
                ('manager_user_id', '=', user.id),
            ])
            managed_dept_ids = set(managed_depts.ids)
            for md in managed_depts:
                managed_dept_ids.update(md.extra_department_ids.ids)

            u = rec.user_id
            dept = rec.department_id or (u and u.crm_department_id) or (u and u.employee_id and u.employee_id.department_id) or (u and u.crm_job_id and u.crm_job_id.department_id)
            if not (dept and dept.id in managed_dept_ids):
                raise ValidationError(_("Access Denied: You are not authorized to approve this voucher."))
        return True


    can_approve = fields.Boolean(compute='_compute_can_approve', string='Can Approve')

    @api.depends_context('uid')
    @api.depends('expense_manager_id', 'batch_id.expense_manager_id', 'user_id', 'submitted_by_user_id')
    def _compute_can_approve(self):
        user = self.env.user
        all_companies = self.env['res.company'].sudo().search([])
        global_mgr_ids = all_companies.mapped('crm_authorized_expense_manager_ids').ids
        is_admin_or_global = user._is_admin() or user.has_group('base.group_system') or (user.id in (1, 2)) or (user.id in global_mgr_ids)
        managed_depts = self.env['hr.department'].sudo().search([
            ('voucher_approval_active', '=', True),
            '|',
            ('voucher_manager_id', '=', user.id),
            ('manager_user_id', '=', user.id),
        ])
        managed_dept_ids = set(managed_depts.ids)
        for md in managed_depts:
            managed_dept_ids.update(md.extra_department_ids.ids)

        for rec in self:
            is_own = (rec.user_id.id == user.id or (rec.submitted_by_user_id and rec.submitted_by_user_id.id == user.id))
            if is_admin_or_global:
                if is_own and not (user._is_admin() or user.has_group('base.group_system') or user.id in (1, 2)):
                    rec.can_approve = False
                else:
                    rec.can_approve = True
            elif is_own:
                rec.can_approve = False
            elif (rec.expense_manager_id and rec.expense_manager_id.id == user.id) or (rec.batch_id and rec.batch_id.expense_manager_id and rec.batch_id.expense_manager_id.id == user.id):
                rec.can_approve = True
            elif managed_dept_ids:
                u = rec.user_id
                d = rec.department_id or (u and u.crm_department_id) or (u and u.employee_id and u.employee_id.department_id) or (u and u.crm_job_id and u.crm_job_id.department_id)
                rec.can_approve = bool(d and d.id in managed_dept_ids)
            else:
                rec.can_approve = False

    def action_approve(self):
        self._check_voucher_approval_access()
        # If over budget and not confirmed, prompt manager with wizard showing max allowed budget
        if not self.env.context.get('budget_approved_confirmed'):
            over_budget_lines = []
            for rec in self:
                max_amt = rec.allowed_budget_limit or 0.0
                if max_amt > 0 and (rec.amount or 0.0) > max_amt:
                    over_budget_lines.append(rec)
            if over_budget_lines:
                msg = "<div class='p-2'><p class='mb-2'>The following expense exceeds the allowed budget:</p><ul class='mb-3'>"
                for l in over_budget_lines:
                    msg += f"<li><b>{l.user_id.name or 'Employee'}</b> ({l.expense_type_id.name or 'Expense'}): Entered <b>₹ {l.amount:,.2f}</b>, Allowed Budget Limit is <b>₹ {l.allowed_budget_limit:,.2f}</b>.</li>"
                total_allowed = sum(l.allowed_budget_limit for l in over_budget_lines)
                msg += f"</ul><p class='text-muted small mb-0'>Approving will pass only the allowed budget amount (₹ {total_allowed:,.2f}) instead of the full over-budget amount. Do you wish to continue?</p></div>"
                view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_budget_confirm_wizard_form', raise_if_not_found=False)
                return {
                    'name': _('Over Budget Expense Approval Confirmation'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'service.ticket.voucher.budget.confirm.wizard',
                    'view_mode': 'form',
                    'view_id': view.id if view else False,
                    'target': 'new',
                    'context': {
                        'default_message_html': msg,
                        'voucher_approval_target_ids': self.ids,
                    },
                }

        for rec in self:
            approved_val = rec.amount or 0.0
            if rec.allowed_budget_limit and rec.allowed_budget_limit > 0 and (rec.amount or 0.0) > rec.allowed_budget_limit:
                approved_val = rec.allowed_budget_limit
            vals = {
                'status': 'approved',
                'approved_amount': approved_val,
                'expense_manager_id': self.env.user.id,
                'reject_reason': False,
            }
            rec.sudo().write(vals)
            if rec.batch_id:
                rec.batch_id._compute_status()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_approve_all(self):
        self._check_voucher_approval_access()
        # If over budget and not confirmed, prompt manager with wizard
        if not self.env.context.get('budget_approved_confirmed'):
            all_lines = self.batch_id.line_ids if self.batch_id else self
            over_budget_lines = all_lines.filtered(lambda l: (l.allowed_budget_limit or 0.0) > 0 and (l.amount or 0.0) > l.allowed_budget_limit)
            if over_budget_lines:
                msg = "<div class='p-2'><p class='mb-2'>The following expense(s) exceed the allowed budget:</p><ul class='mb-3'>"
                for l in over_budget_lines:
                    msg += f"<li><b>{l.user_id.name or 'Employee'}</b> ({l.expense_type_id.name or 'Expense'}): Entered <b>₹ {l.amount:,.2f}</b>, Allowed Budget Limit is <b>₹ {l.allowed_budget_limit:,.2f}</b>.</li>"
                msg += "</ul><p class='text-muted small mb-0'>Approving will pass only the allowed budget amount instead of over-budget amounts. Do you wish to continue?</p></div>"
                view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_budget_confirm_wizard_form', raise_if_not_found=False)
                return {
                    'name': _('Over Budget Expense Approval Confirmation'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'service.ticket.voucher.budget.confirm.wizard',
                    'view_mode': 'form',
                    'view_id': view.id if view else False,
                    'target': 'new',
                    'context': {
                        'default_message_html': msg,
                        'voucher_approval_all_batch_id': self.batch_id.id if self.batch_id else False,
                    },
                }

        for rec in self:
            target = rec.batch_id.line_ids if rec.batch_id else rec
            for t_line in target:
                appr_val = t_line.amount or 0.0
                if t_line.allowed_budget_limit and t_line.allowed_budget_limit > 0 and (t_line.amount or 0.0) > t_line.allowed_budget_limit:
                    appr_val = t_line.allowed_budget_limit
                vals = {
                    'status': 'approved',
                    'approved_amount': appr_val,
                    'expense_manager_id': self.env.user.id,
                    'reject_reason': False,
                }
                t_line.sudo().write(vals)
            if rec.batch_id:
                rec.batch_id.sudo().write({'expense_manager_id': self.env.user.id})
                rec.batch_id._compute_status()
                submitter = rec.batch_id.submitted_by_user_id or rec.batch_id.user_id
                if submitter and submitter.partner_id:
                    rec.batch_id.message_post(
                        body=f"<b>Voucher Approved</b><br/>"
                             f"Your voucher <b>{rec.batch_id.name}</b> has been approved by <b>{self.env.user.name}</b>.",
                        subject=f"Voucher Approved: {rec.batch_id.name}",
                        partner_ids=[submitter.partner_id.id],
                        message_type='notification',
                        subtype_xmlid='mail.mt_comment',
                    )
                    try:
                        self.env['bus.bus']._sendone(
                            submitter.partner_id,
                            'crm_notification',
                            {
                                'title': 'Voucher Approved',
                                'message': f"Your voucher {rec.batch_id.name} was approved (₹ {rec.batch_id.total_amount:,.2f}).",
                                'model': 'service.ticket.voucher.batch',
                                'res_id': rec.batch_id.id,
                            }
                        )
                    except Exception:
                        pass
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('All Expenses Approved'),
                'message': _('All lines in this voucher have been approved.'),
                'type': 'success',
                'sticky': False,
            }
        }

    def action_reject_all(self):
        self._check_voucher_approval_access()
        line = self[:1]
        batch = line.batch_id if line else False
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_reject_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Reject Voucher Submission'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.reject.wizard',
            'view_mode': 'form',
            'view_id': view.id if view else False,
            'target': 'new',
            'context': {
                'default_batch_id': batch.id if batch else False,
                'default_voucher_line_id': False,
                'default_reject_reason': '',
            },
        }

    def action_pay_line(self):
        """Mark this individual expense line as Paid."""
        self._check_voucher_approval_access()
        for rec in self:
            if rec.status in ('approved', 'partially_approved'):
                rec.sudo().write({'status': 'paid'})
                if rec.batch_id:
                    rec.batch_id._compute_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Line Paid'),
                'message': _('Expense line marked as Paid.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            }
        }

    def action_toggle_recovery_select(self):
        self.ensure_one()
        # Validation: Only allow selecting Paid or Partially Paid lines
        if not self.is_selected_for_recovery:
            if self.status not in ('paid', 'partially_paid'):
                status_label = dict(self._fields['status'].selection).get(self.status, self.status or 'Draft')
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Cannot Select Expense'),
                        'message': _('Recovery can only be claimed on Paid or Partially Paid expense lines. This line status is "%s".') % status_label,
                        'type': 'warning',
                        'sticky': False,
                    }
                }
            if self.recovery_status == 'recovered':
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Already Recovered'),
                        'message': _('This expense line has already been fully recovered.'),
                        'type': 'warning',
                        'sticky': False,
                    }
                }
            if self.recovery_status == 'pending':
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Recovery Pending'),
                        'message': _('A recovery claim is already pending for this expense line.'),
                        'type': 'warning',
                        'sticky': False,
                    }
                }

        self.is_selected_for_recovery = not self.is_selected_for_recovery
        if self.batch_id:
            self.batch_id.invalidate_recordset(['has_selected_recoverable_lines'])
            self.batch_id._compute_has_selected_recoverable_lines()
        self.invalidate_recordset(['has_selected_recoverable_lines'])

        return False

    def action_toggle_select_all_recovery(self):
        self.ensure_one()
        if self.batch_id:
            return self.batch_id.action_toggle_select_all_recovery()
        lines = (self.ticket_voucher_line_ids or self).filtered(
            lambda l: l.status in ('paid', 'partially_paid') and l.recovery_status == 'none'
        )
        if not lines:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Paid Expenses'),
                    'message': _('No paid expenses are currently available for recovery on this voucher.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }
        all_selected = all(l.is_selected_for_recovery for l in lines)
        lines.write({'is_selected_for_recovery': not all_selected})
        self.invalidate_recordset(['has_selected_recoverable_lines'])
        self._compute_has_selected_recoverable_lines()
        return not all_selected

    def action_mark_paid(self):
        self._check_voucher_approval_access()
        for rec in self:
            if rec.batch_id:
                to_pay = rec.batch_id.line_ids.filtered(lambda l: l.status not in ('rejected', 'paid'))
                if to_pay:
                    to_pay.sudo().write({'status': 'paid'})
                rec.batch_id._compute_status()
            else:
                if rec.status != 'rejected':
                    rec.sudo().write({'status': 'paid'})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payment Recorded'),
                'message': _('Voucher marked as Paid.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            }
        }

    def action_reset_to_submitted(self):
        """Rollback: Reset all lines in the voucher back to Submitted so manager can re-evaluate."""
        self._check_voucher_approval_access()
        for rec in self:
            if rec.batch_id and rec.batch_id.status in ('paid', 'partially_paid'):
                raise UserError(_("Cannot reset a voucher that is already paid or partially paid."))
            if rec.status in ('paid', 'partially_paid'):
                raise UserError(_("Cannot reset an expense that is already paid or partially paid."))
            target = rec.batch_id.line_ids if rec.batch_id else rec
            target.sudo().write({
                'status': 'submitted',
                'reject_reason': False,
            })
            if rec.batch_id:
                rec.batch_id._compute_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Voucher Rolled Back'),
                'message': _('Voucher lines reset to Submitted for re-evaluation.'),
                'type': 'info',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            }
        }

    def action_reset_line(self):
        """Rollback a single line back to Submitted."""
        self._check_voucher_approval_access()
        for rec in self:
            if rec.status in ('paid', 'partially_paid'):
                raise UserError(_("Cannot reset an expense that is already paid or partially paid."))
            rec.sudo().write({
                'status': 'submitted',
                'reject_reason': False,
            })
            if rec.batch_id:
                rec.batch_id._compute_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Line Reset'),
                'message': _('Expense line reset to Submitted.'),
                'type': 'info',
                'sticky': False,
            }
        }

    def action_reject(self):
        line = self[:1]
        if not line:
            return False
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_reject_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Reject Voucher Remark'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.reject.wizard',
            'view_mode': 'form',
            'view_id': view.id if view else False,
            'target': 'new',
            'context': {
                'default_voucher_line_id': line.id,
                'default_batch_id': False,
                'default_reject_reason': line.reject_reason or '',
            },
        }

    def action_view_description(self):
        self.ensure_one()
        return {
            'name': _('Expense Description'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.desc.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_description': self.description or 'No description provided.',
                'default_voucher_line_id': self.id,
            },
        }

    def action_view_reject_reason(self):
        self.ensure_one()
        eff_reason = self.recovery_reason or self.reject_reason or 'No reason provided.'
        wiz = self.env['service.ticket.voucher.reason.wizard'].create({
            'voucher_line_id': self.id,
            'employee_name': self.user_id.name or 'Employee',
            'expense_type_name': self.expense_type_id.name or 'Expense',
            'currency_id': self.currency_id.id if self.currency_id else self.env.company.currency_id.id,
            'recovery_amount': self.amount_recovered or self.amount_to_recover or 0.0,
            'reason': eff_reason,
        })
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_reason_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Reject / Recovery Reason'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.reason.wizard',
            'view_mode': 'form',
            'res_id': wiz.id,
            'view_id': view.id if view else False,
            'target': 'new',
        }

    def action_claim_recovery(self):
        self.ensure_one()
        self._check_voucher_approval_access()
        if self.status not in ('paid', 'partially_paid'):
            raise UserError(_("Recovery can only be claimed on Paid or Partially Paid expenses."))
        if self.recovery_status == 'recovered':
            raise UserError(_("This expense line has already been fully recovered."))
        if self.recovery_status == 'pending':
            raise UserError(_("A recovery claim is already pending for this expense line."))
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_recovery_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Claim Excess / Mistake Recovery'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.recovery.wizard',
            'view_mode': 'form',
            'view_id': view.id if view else False,
            'target': 'new',
            'context': {
                'default_voucher_line_id': self.id,
            },
        }

    def action_claim_recovery_batch(self):
        self.ensure_one()
        self._check_voucher_approval_access()
        if self.batch_id:
            return self.batch_id.action_claim_recovery()

        lines = self.ticket_voucher_line_ids or self
        selected_lines = lines.filtered(
            lambda l: l.is_selected_for_recovery and l.status in ('paid', 'partially_paid') and l.recovery_status == 'none'
        )
        if not selected_lines:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Lines Selected'),
                    'message': _('Please select at least one paid expense line to claim recovery.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }

        wiz = self.env['service.ticket.voucher.batch.recovery.wizard'].sudo().create({
            'batch_id': self.batch_id.id if self.batch_id else False,
            'reason': '',
            'line_ids': [(0, 0, {
                'voucher_line_id': l.id,
                'paid_amount': l.approved_amount or l.amount or 0.0,
                'recovery_amount': 0.0,
            }) for l in selected_lines],
        })

        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_batch_recovery_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Claim Excess / Mistake Recovery'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.batch.recovery.wizard',
            'view_mode': 'form',
            'res_id': wiz.id,
            'view_id': view.id if view else False,
            'target': 'new',
            'flags': {'mode': 'edit'},
            'context': {
                'form_view_initial_mode': 'edit',
            },
        }

    def action_record_payback(self):
        self.ensure_one()
        self._check_voucher_approval_access()
        if self.recovery_status != 'pending':
            raise UserError(_("No pending recovery found on this line to record payback for."))
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_payback_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Record Employee Payback'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.payback.wizard',
            'view_mode': 'form',
            'view_id': view.id if view else False,
            'target': 'new',
            'context': {
                'default_voucher_line_id': self.id,
            },
        }

    def action_open_expense_settings(self):
        setting = self.env['expense.setting'].sudo().get_setting()
        return {
            'name': _('Voucher Settings'),
            'type': 'ir.actions.act_window',
            'res_model': 'expense.setting',
            'res_id': setting.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_preview_bill(self):
        self.ensure_one()
        total_atts = len(self.bill_attachment_ids)
        first_name = (self.bill_attachment_ids and self.bill_attachment_ids[0].name) or self.bill_filename or (self.expense_type_id and self.expense_type_id.name) or 'Receipt'
        if total_atts > 1:
            title = _('Bill Preview - %s (+%d more)') % (first_name, total_atts - 1)
        else:
            title = _('Bill Preview - %s') % first_name
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_line_preview_form', raise_if_not_found=False)
        return {
            'name': title,
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.line',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(view.id if view else False, 'form')],
            'target': 'new',
            'context': {'dialog_size': 'extra-large'},
        }

    def action_download_bill(self):
        self.ensure_one()
        att = self.bill_attachment_ids[:1]
        if att:
            return {
                'type': 'ir.actions.act_url',
                'url': f'/web/content/{att.id}?download=true',
                'target': 'self',
            }
        elif self.bill_file:
            return {
                'type': 'ir.actions.act_url',
                'url': f'/web/content?model=service.ticket.voucher.line&id={self.id}&field=bill_file&filename={self.bill_filename or "receipt"}&download=true',
                'target': 'self',
            }
        return False



class ServiceTicketVoucherBudgetConfirmWizard(models.TransientModel):
    _name = 'service.ticket.voucher.budget.confirm.wizard'
    _description = 'Confirm Over Budget Voucher Warning'

    ticket_id = fields.Many2one('service.ticket', string='Service Ticket', required=False)
    batch_id = fields.Many2one('service.ticket.voucher.batch', string='Voucher Submission', required=False)
    message_html = fields.Html(string='Message', readonly=True, sanitize=False)

    def action_confirm(self):
        self.ensure_one()
        # If confirming approval from manager side
        target_ids = self.env.context.get('voucher_approval_target_ids')
        if target_ids:
            lines = self.env['service.ticket.voucher.line'].browse(target_ids)
            return lines.with_context(budget_approved_confirmed=True).action_approve()

        batch_id = self.env.context.get('voucher_approval_all_batch_id')
        if batch_id:
            batch = self.env['service.ticket.voucher.batch'].browse(batch_id)
            lines = batch.line_ids
            return lines.with_context(budget_approved_confirmed=True).action_approve_all()

        if self.batch_id:
            return self.batch_id.with_context(voucher_budget_confirmed=True).action_add_voucher_line()
        if self.ticket_id:
            return self.ticket_id.with_context(voucher_budget_confirmed=True).action_add_voucher_line()
        return {'type': 'ir.actions.act_window_close'}


class ServiceTicketVoucherRejectWizard(models.TransientModel):
    _name = 'service.ticket.voucher.reject.wizard'
    _description = 'Reject Voucher Remark Wizard'

    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Voucher Line', required=False)
    batch_id = fields.Many2one('service.ticket.voucher.batch', string='Voucher Submission')
    batch_name = fields.Char(related='batch_id.name', string='Voucher ID', readonly=True)
    batch_employee_names = fields.Char(related='batch_id.all_employee_names', string='Employees', readonly=True)
    batch_total_amount = fields.Monetary(related='batch_id.total_amount', string='Total Amount', currency_field='currency_id', readonly=True)
    employee_name = fields.Char(related='voucher_line_id.user_id.name', string='Employee', readonly=True)
    expense_type_name = fields.Char(related='voucher_line_id.expense_type_id.name', string='Expense Type', readonly=True)
    amount = fields.Monetary(related='voucher_line_id.amount', string='Amount', currency_field='currency_id', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id.id)
    reject_reason = fields.Text(string='Rejection Remark / Reason', required=True)

    def action_confirm_reject(self):
        self.ensure_one()
        reason = self.reject_reason or 'No reason specified'

        # Case 1: Reject All / Entire Submission Batch
        if self.batch_id:
            batch = self.batch_id
            batch.line_ids.sudo().write({
                'status': 'rejected',
                'reject_reason': reason,
                'expense_manager_id': self.env.user.id,
            })
            batch.sudo().write({
                'expense_manager_id': self.env.user.id,
            })
            batch.invalidate_recordset()
            batch._compute_status()
            submitter = batch.submitted_by_user_id or batch.user_id
            if submitter and submitter.partner_id:
                msg = batch.message_post(
                    body=f"<b>Voucher Rejected</b><br/>"
                         f"Your voucher <b>{batch.name}</b> has been rejected by <b>{self.env.user.name}</b>.<br/>"
                         f"Reason: <i>{reason}</i>",
                    subject=f"Voucher Rejected: {batch.name}",
                    partner_ids=[submitter.partner_id.id],
                    message_type='notification',
                    subtype_xmlid='mail.mt_comment',
                )
                if msg:
                    try:
                        msg.sudo().write({'partner_ids': [(4, submitter.partner_id.id)]})
                    except Exception:
                        pass
                try:
                    self.env['bus.bus']._sendone(
                        submitter.partner_id,
                        'crm_notification',
                        {
                            'title': f'Voucher Rejected: {batch.name}',
                            'message': f"Voucher {batch.name} was rejected: {reason}",
                            'model': 'service.ticket.voucher.batch',
                            'res_id': batch.id,
                        }
                    )
                except Exception:
                    pass
                try:
                    self.env['crm.notification'].create_notification(
                        user=submitter,
                        title=f'Voucher Rejected: {batch.name}',
                        summary=f"Voucher {batch.name} was rejected by {self.env.user.name}. Reason: {reason}",
                        category='voucher',
                        sender=self.env.user,
                        res_model='service.ticket.voucher.batch',
                        res_id=batch.id,
                        record_ref_name=batch.name,
                    )
                except Exception:
                    pass
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('All Expenses Rejected'),
                    'message': _('All lines in this voucher have been rejected.'),
                    'type': 'danger',
                    'sticky': False,
                    'next': {'type': 'ir.actions.client', 'tag': 'reload'},
                }
            }

        # Case 2: Reject Single Voucher Line
        elif self.voucher_line_id:
            line = self.voucher_line_id
            line.sudo().write({
                'status': 'rejected',
                'reject_reason': reason,
                'expense_manager_id': self.env.user.id,
            })
            batch = line.batch_id
            if batch:
                batch.invalidate_recordset()
                batch._compute_status()
                submitter = batch.submitted_by_user_id or batch.user_id
                if submitter and submitter.partner_id:
                    emp_name = line.user_id.name or 'Employee'
                    batch.message_post(
                        body=f"<b>Voucher Line Rejected</b><br/>"
                             f"Expense line for <b>{emp_name}</b> ({line.expense_type_id.name or 'Expense'}: {line.amount}) in <b>{batch.name}</b> has been rejected by <b>{self.env.user.name}</b>.<br/>"
                             f"Reason: <i>{reason}</i>",
                        subject=f"Voucher Line Rejected: {batch.name}",
                        partner_ids=[submitter.partner_id.id],
                        message_type='notification',
                        subtype_xmlid='mail.mt_comment',
                    )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Expense Line Rejected'),
                    'message': _('The expense line has been rejected.'),
                    'type': 'danger',
                    'sticky': False,
                    'next': {'type': 'ir.actions.client', 'tag': 'reload'},
                }
            }

        return {'type': 'ir.actions.client', 'tag': 'reload'}


class ServiceTicketVoucherDescWizard(models.TransientModel):
    _name = 'service.ticket.voucher.desc.wizard'
    _description = 'View Expense Description'

    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Voucher Line', readonly=True)
    description = fields.Text(string='Description', readonly=True)


class ServiceTicketVoucherReasonWizard(models.TransientModel):
    _name = 'service.ticket.voucher.reason.wizard'
    _description = 'View Rejection / Recovery Reason'

    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Expense Line', readonly=True)
    employee_name = fields.Char(string='Employee', readonly=True)
    expense_type_name = fields.Char(string='Expense Type', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    recovery_amount = fields.Monetary(string='Recovery Amount', currency_field='currency_id', readonly=True)
    reason = fields.Text(string='Reason / Remark', readonly=True)


class ServiceTicketVoucherBatch(models.Model):
    _name = 'service.ticket.voucher.batch'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Service Ticket Voucher Submission'
    _order = 'id desc'

    active = fields.Boolean(string='Active', default=True)
    name = fields.Char(string='Voucher ID', default=lambda self: _('New'))
    voucher_id = fields.Char(related='name', string='Voucher ID', store=True, readonly=True)
    create_date = fields.Datetime(string='Submitted Date', readonly=True)

    def write(self, vals):
        res = super(ServiceTicketVoucherBatch, self).write(vals)
        if 'active' in vals:
            self.mapped('line_ids').write({'active': vals['active']})
        return res

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                if vals.get('ticket_id'):
                    seq_val = (
                        self.env['ir.sequence'].next_by_code('shared.voucher.seq')
                        or self.env['ir.sequence'].next_by_code('service.ticket.voucher.seq')
                    )
                    if not seq_val:
                        year = fields.Date.today().year
                        count = self.search_count([('ticket_id', '!=', False)]) + 1
                        seq_val = f"VCH-{year}-{count:05d}"
                    vals['name'] = seq_val
                else:
                    seq_val = (
                        self.env['ir.sequence'].next_by_code('shared.voucher.seq')
                        or self.env['ir.sequence'].next_by_code('general.voucher.seq')
                    )
                    if not seq_val:
                        year = fields.Date.today().year
                        count = self.search_count([('ticket_id', '=', False)]) + 1
                        seq_val = f"GEN-VCH-{year}-{count:05d}"
                    vals['name'] = seq_val
            emp_id = vals.get('user_id') or self.env.user.id
            emp = self.env['res.users'].browse(emp_id)
            approver = self.env['service.ticket']._get_voucher_approver_for_employee(emp)
            if approver:
                vals['expense_manager_id'] = approver.id
        return super(ServiceTicketVoucherBatch, self).create(vals_list)
    submission_date = fields.Date(string='Submission Date', default=fields.Date.context_today, index=True)
    expense_date = fields.Date(related='submission_date', string='Expense Date', readonly=True)
    expense_dates = fields.Char(string='Expense Date', compute='_compute_expense_dates')
    ticket_id = fields.Many2one('service.ticket', string='Service Ticket', required=False, ondelete='cascade')
    voucher_type = fields.Selection([
        ('ticket', 'Service Ticket'),
        ('general', 'General Expense'),
    ], string='Voucher Type', compute='_compute_voucher_type', store=True)

    @api.depends('ticket_id')
    def _compute_voucher_type(self):
        for rec in self:
            rec.voucher_type = 'ticket' if rec.ticket_id else 'general'

    user_id = fields.Many2one('res.users', string='Employee', required=True, default=lambda self: self.env.user)
    is_voucher_owner = fields.Boolean(
        string='Is Voucher Owner',
        compute='_compute_is_voucher_owner',
        store=False,
    )

    def _compute_is_voucher_owner(self):
        user = self.env.user
        for rec in self:
            rec.is_voucher_owner = bool(
                rec.user_id.id == user.id or
                rec.submitted_by_user_id.id == user.id
            )

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None, *args, **kwargs):
        """Strict Draft Privacy:
        Draft vouchers are private to the creator/submitting employee only.
        Administrators, Global Expense Managers, and Department Approvers can only see
        vouchers once submitted (status != 'draft'), unless it is their own draft voucher.
        """
        if self.env.su:
            return super(ServiceTicketVoucherBatch, self)._search(domain, offset=offset, limit=limit, order=order, *args, **kwargs)
        user = self.env.user
        extra_domain = [
            '|',
            ('user_id', '=', user.id),
            '|',
            ('submitted_by_user_id', '=', user.id),
            ('status', '!=', 'draft'),
        ]
        domain = expression.AND([domain or [], extra_domain])
        return super(ServiceTicketVoucherBatch, self)._search(domain, offset=offset, limit=limit, order=order, *args, **kwargs)
    submitted_by_user_id = fields.Many2one(
        'res.users',
        string='Submitted By',
        compute='_compute_submitted_by_user_id',
        store=True,
        readonly=False,
        default=lambda self: self.env.user,
    )

    @api.depends('create_uid', 'user_id')
    def _compute_submitted_by_user_id(self):
        for rec in self:
            if not rec.submitted_by_user_id or rec.submitted_by_user_id.id == 1:
                rec.submitted_by_user_id = rec.create_uid if rec.create_uid and rec.create_uid.id != 1 else rec.user_id

    other_employee_names = fields.Char(
        string='Other Employees',
        compute='_compute_other_employee_names',
        store=True,
        readonly=False,
    )

    @api.depends('submitted_by_user_id', 'user_id', 'line_ids.user_id.name')
    def _compute_other_employee_names(self):
        for rec in self:
            submitter_name = (rec.submitted_by_user_id.name if rec.submitted_by_user_id and rec.submitted_by_user_id.id != 1 else rec.user_id.name) or ''
            names = []
            for emp_name in rec.line_ids.mapped('user_id.name'):
                if emp_name and emp_name != submitter_name and emp_name not in names:
                    names.append(emp_name)
            rec.other_employee_names = ", ".join(names) if names else ""
    all_employee_names = fields.Char(compute='_compute_all_employee_names', string='Employees', store=True)
    voucher_employee_names = fields.Char(related='all_employee_names', string='Employees', readonly=True)
    ticket_voucher_line_ids = fields.One2many(related='line_ids', string='Voucher Expenses', readonly=True)

    @api.depends('line_ids.expense_date', 'line_ids.expense_date_to')
    def _compute_expense_dates(self):
        for rec in self:
            start_dates = [l.expense_date for l in rec.line_ids if l.expense_date]
            end_dates = [l.expense_date_to or l.expense_date for l in rec.line_ids if (l.expense_date_to or l.expense_date)]
            if start_dates and end_dates:
                min_d = min(start_dates)
                max_d = max(end_dates)
                if min_d == max_d:
                    rec.expense_dates = min_d.strftime('%d/%m/%Y')
                else:
                    rec.expense_dates = f"{min_d.strftime('%d/%m/%Y')} - {max_d.strftime('%d/%m/%Y')}"
            else:
                rec.expense_dates = ""

    @api.depends('user_id.name', 'other_employee_names', 'line_ids.user_id.name')
    def _compute_all_employee_names(self):
        for rec in self:
            names = []
            if rec.user_id and rec.user_id.name:
                names.append(rec.user_id.name)
            if rec.other_employee_names:
                for n in rec.other_employee_names.split(','):
                    n_clean = n.strip()
                    if n_clean and n_clean not in names:
                        names.append(n_clean)
            for line in rec.line_ids:
                if line.user_id and line.user_id.name and line.user_id.name not in names:
                    names.append(line.user_id.name)
            rec.all_employee_names = ", ".join(names) if names else (rec.user_id.name or "")

    line_ids = fields.One2many('service.ticket.voucher.line', 'batch_id', string='Expense Lines')

    # Quick Add Expense fields for Voucher Batch Form (General Expenses & Service Ticket)
    new_voucher_user_ids = fields.Many2many(
        'res.users',
        'voucher_batch_new_users_rel',
        'batch_id',
        'user_id',
        string='Employee(s)',
        domain="[('share', '=', False)]",
        default=lambda self: [self.env.user.id],
    )
    new_voucher_expense_type_id = fields.Many2one(
        'service.ticket.expense.type',
        string='Expense Type',
        domain="[('active', '=', True)]",
    )
    allowed_voucher_expense_type_ids = fields.Many2many(
        'service.ticket.expense.type',
        compute='_compute_batch_allowed_voucher_expense_type_ids',
        string='Allowed Expense Types',
    )
    new_voucher_is_km = fields.Boolean(
        compute='_compute_batch_new_voucher_is_km',
        string='Is KM Based',
    )
    new_voucher_is_daily = fields.Boolean(
        compute='_compute_batch_new_voucher_is_daily',
        string='Is Daily Calculation',
    )
    new_voucher_date = fields.Date(
        string='Expense Date',
        default=fields.Date.context_today,
    )
    new_voucher_date_to = fields.Date(string='To Date')
    new_voucher_days = fields.Integer(
        compute='_compute_batch_new_voucher_days',
        string='Days',
    )
    new_voucher_total_km = fields.Float(string='Total KM')
    new_voucher_rate_per_km = fields.Float(
        compute='_compute_batch_new_voucher_rate_per_km',
        string='Rate/KM (₹)',
        readonly=True,
    )

    @api.depends('new_voucher_expense_type_id', 'new_voucher_user_ids', 'user_id')
    def _compute_batch_new_voucher_rate_per_km(self):
        for rec in self:
            if rec.new_voucher_expense_type_id and rec.new_voucher_expense_type_id.is_km_based:
                target_u = (rec.new_voucher_user_ids and rec.new_voucher_user_ids[:1]) or rec.user_id or self.env.user
                rec.new_voucher_rate_per_km = rec.new_voucher_expense_type_id.get_effective_km_rate(user=target_u)
            else:
                rec.new_voucher_rate_per_km = 0.0
    new_voucher_description = fields.Char(string='Description')
    new_voucher_amount = fields.Monetary(
        string='Amount',
        currency_field='currency_id',
        default=0.0,
    )
    new_voucher_bill_attachment_ids = fields.Many2many(
        'ir.attachment',
        'voucher_batch_new_bill_att_rel',
        'batch_id',
        'att_id',
        string='Bills & Receipts',
    )
    new_voucher_budget_info_html = fields.Html(
        compute='_compute_batch_new_voucher_budget_info_html',
        string='Budget Info Display',
        sanitize=False,
    )
    has_km_lines = fields.Boolean(
        compute='_compute_batch_has_km_lines',
        string='Has KM Lines',
    )
    voucher_draft_dates = fields.Char(
        compute='_compute_batch_draft_strip',
        string='Expense Dates',
    )
    has_draft_lines = fields.Boolean(
        compute='_compute_batch_draft_strip',
        string='Has Draft Lines',
    )

    @api.depends('new_voucher_user_ids')
    def _compute_batch_allowed_voucher_expense_type_ids(self):
        all_types = self.env['service.ticket.expense.type'].search([('active', '=', True)])
        for rec in self:
            target_users = rec.new_voucher_user_ids or self.env.user
            allowed_ids = []
            for t in all_types:
                if not t.job_ids:
                    # Global expense type -> allowed for everyone
                    allowed_ids.append(t.id)
                else:
                    # Restricted expense type -> all target users must have an allowed job position
                    user_ok = True
                    for u in target_users:
                        u_jobs = t._get_user_job_positions(user=u)
                        if not any(j.id in u_jobs for j in t.job_ids):
                            user_ok = False
                            break
                    if user_ok:
                        allowed_ids.append(t.id)
            rec.allowed_voucher_expense_type_ids = all_types.browse(allowed_ids)

    @api.onchange('new_voucher_user_ids')
    def _onchange_batch_new_voucher_user_ids_filter_type(self):
        self._compute_batch_allowed_voucher_expense_type_ids()
        exp_type = self.new_voucher_expense_type_id
        if exp_type and exp_type.job_ids:
            for u in self.new_voucher_user_ids:
                u_jobs = exp_type._get_user_job_positions(user=u)
                if not any(j.id in u_jobs for j in exp_type.job_ids):
                    self.new_voucher_expense_type_id = False
                    break
        self._compute_batch_new_voucher_budget_info_html()

    @api.depends('new_voucher_expense_type_id', 'new_voucher_expense_type_id.is_km_based')
    def _compute_batch_new_voucher_is_km(self):
        for rec in self:
            rec.new_voucher_is_km = bool(rec.new_voucher_expense_type_id and rec.new_voucher_expense_type_id.is_km_based)

    @api.depends('new_voucher_expense_type_id', 'new_voucher_expense_type_id.calculation_type', 'new_voucher_expense_type_id.is_km_based')
    def _compute_batch_new_voucher_is_daily(self):
        for rec in self:
            rec.new_voucher_is_daily = bool(
                rec.new_voucher_expense_type_id and (
                    rec.new_voucher_expense_type_id.is_km_based or
                    rec.new_voucher_expense_type_id.calculation_type == 'daily'
                )
            )

    @api.depends('new_voucher_date', 'new_voucher_date_to', 'new_voucher_is_daily')
    def _compute_batch_new_voucher_days(self):
        for rec in self:
            if rec.new_voucher_is_daily and rec.new_voucher_date and rec.new_voucher_date_to:
                diff = (rec.new_voucher_date_to - rec.new_voucher_date).days + 1
                rec.new_voucher_days = max(diff, 1)
            else:
                rec.new_voucher_days = 1

    @api.depends('line_ids.is_km_based')
    def _compute_batch_has_km_lines(self):
        for rec in self:
            rec.has_km_lines = any(l.is_km_based for l in rec.line_ids)

    @api.depends('line_ids.status', 'line_ids.expense_date', 'line_ids.expense_date_to')
    def _compute_batch_draft_strip(self):
        for rec in self:
            drafts = rec.line_ids.filtered(lambda l: l.status == 'draft')
            rec.has_draft_lines = bool(drafts)
            start_dates = [l.expense_date for l in drafts if l.expense_date]
            end_dates = [l.expense_date_to or l.expense_date for l in drafts if (l.expense_date_to or l.expense_date)]
            if start_dates and end_dates:
                min_d = min(start_dates)
                max_d = max(end_dates)
                if min_d == max_d:
                    rec.voucher_draft_dates = min_d.strftime('%d/%m/%Y')
                else:
                    rec.voucher_draft_dates = f"{min_d.strftime('%d/%m/%Y')} - {max_d.strftime('%d/%m/%Y')}"
            else:
                rec.voucher_draft_dates = ""

    @api.depends('new_voucher_expense_type_id', 'new_voucher_user_ids', 'new_voucher_date', 'new_voucher_date_to', 'new_voucher_days')
    def _compute_batch_new_voucher_budget_info_html(self):
        for rec in self:
            exp_type = rec.new_voucher_expense_type_id
            if not exp_type:
                rec.new_voucher_budget_info_html = False
                continue

            target_users = rec.new_voucher_user_ids or self.env.user
            pill_badge = "background:#e0f2fe; color:#0369a1; border:1px solid #bae6fd; font-weight:600; border-radius:9999px; padding:2px 10px; white-space:nowrap;"
            pill_total = "background:#e0f2fe; color:#0369a1; border:1px solid #bae6fd; font-weight:700; border-radius:9999px; padding:2px 10px; white-space:nowrap;"

            if exp_type.is_km_based:
                items_html = []
                for u in target_users:
                    role_name = self.env['service.ticket']._get_user_role_display(u)
                    role_str = f" ({role_name})" if role_name else ""
                    rate = exp_type.get_effective_km_rate(user=u)
                    items_html.append(f"<span class='badge' style='{pill_badge}'>{u.name}{role_str}: ₹{rate:,.2f}/KM</span>")
                rec.new_voucher_budget_info_html = f"""
                <div class="d-flex align-items-center gap-2 flex-wrap py-1" style="font-size:12px; color:#0c4a6e; line-height:1.6; row-gap:6px;">
                    <span style="white-space:nowrap;">Allowed Rate for <strong>KM Expense</strong>:</span>
                    {" ".join(items_html)}
                </div>
                """
            else:
                total_limit = 0.0
                has_any_limit = False
                items_html = []
                days = rec.new_voucher_days if exp_type.calculation_type == 'daily' else 1
                days_label = f" ({days} Days)" if (exp_type.calculation_type == 'daily' and days > 1) else ""
                for u in target_users:
                    role_name = self.env['service.ticket']._get_user_role_display(u)
                    role_str = f" ({role_name})" if role_name else ""
                    base_limit = exp_type.get_effective_budget_limit(user=u)
                    limit = base_limit * days
                    if limit > 0:
                        has_any_limit = True
                        total_limit += limit
                        items_html.append(f"<span class='badge' style='{pill_badge}'>{u.name}{role_str}: ₹{limit:,.2f}{days_label}</span>")
                    else:
                        items_html.append(f"<span class='badge' style='background:#f1f5f9; color:#475569; border:1px solid #cbd5e1; border-radius:9999px; padding:2px 10px; white-space:nowrap;'>{u.name}{role_str}: No Limit</span>")

                unit_label = f" / {days} Days" if (exp_type.calculation_type == 'daily' and days > 1) else (" / day" if exp_type.calculation_type == 'daily' else " / visit")
                if len(target_users) > 1 and has_any_limit:
                    rec.new_voucher_budget_info_html = f"""
                    <div class="d-flex align-items-center gap-2 flex-wrap py-1" style="font-size:12px; color:#0c4a6e; line-height:1.6; row-gap:6px;">
                        <span style="white-space:nowrap;">Allowed Limit for <strong>Group Budget Pool</strong>:</span>
                        <span class="badge" style="{pill_total}">₹{total_limit:,.2f}{unit_label}</span>
                        <span class="text-muted fw-bold mx-1">|</span>
                        {" ".join(items_html)}
                    </div>
                    """
                elif has_any_limit:
                    u = target_users[:1]
                    role_name = self.env['service.ticket']._get_user_role_display(u)
                    role_str = f" ({role_name})" if role_name else ""
                    rec.new_voucher_budget_info_html = f"""
                    <div class="d-flex align-items-center gap-2 flex-wrap py-1" style="font-size:12px; color:#0c4a6e; line-height:1.6; row-gap:6px;">
                        <span style="white-space:nowrap;">Allowed Limit for <strong>{u.name}{role_str}</strong>:</span>
                        <span class="badge" style="{pill_total}">₹{total_limit:,.2f}{unit_label}</span>
                    </div>
                    """
                else:
                    rec.new_voucher_budget_info_html = f"""
                    <div class="py-1" style="font-size:12px; color:#64748b;">
                        <span>No budget limit restriction for this expense type.</span>
                    </div>
                    """

    @api.onchange('new_voucher_expense_type_id', 'new_voucher_user_ids', 'user_id')
    def _onchange_batch_new_voucher_expense_type(self):
        if self.new_voucher_expense_type_id:
            self.new_voucher_is_km = bool(self.new_voucher_expense_type_id.is_km_based)
            if self.new_voucher_is_km:
                target_u = (self.new_voucher_user_ids and self.new_voucher_user_ids[:1]) or self.user_id or self.env.user
                rate = self.new_voucher_expense_type_id.get_effective_km_rate(user=target_u)
                self.new_voucher_rate_per_km = rate
                if self.new_voucher_total_km and rate:
                    self.new_voucher_amount = round(self.new_voucher_total_km * rate, 2)
                elif not self.new_voucher_total_km:
                    self.new_voucher_amount = 0.0
            else:
                self.new_voucher_total_km = 0.0
                self.new_voucher_rate_per_km = 0.0
        else:
            self.new_voucher_is_km = False
            self.new_voucher_total_km = 0.0
            self.new_voucher_rate_per_km = 0.0

    def action_add_voucher_line(self):
        self.ensure_one()
        missing_fields = []
        if not self.new_voucher_user_ids:
            missing_fields.append("Employee(s)")
        if not self.new_voucher_date:
            missing_fields.append("Expense Date")
        if self.new_voucher_is_daily and not self.new_voucher_date_to:
            missing_fields.append("To Date")
        if not self.new_voucher_expense_type_id:
            missing_fields.append("Expense Type")
        if not self.new_voucher_amount or self.new_voucher_amount <= 0:
            missing_fields.append("Amount")

        if missing_fields:
            fields_str = ", ".join(missing_fields)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Missing Required Fields',
                    'message': f"Please fill in the required field(s): {fields_str}.",
                    'type': 'warning',
                    'sticky': False,
                }
            }

        exp_date = self.new_voucher_date
        today = fields.Date.context_today(self)
        if exp_date > today:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Invalid Expense Date',
                    'message': 'Expense Date cannot be in the future.',
                    'type': 'warning',
                    'sticky': False,
                }
            }

        if self.new_voucher_is_daily and self.new_voucher_date_to:
            if self.new_voucher_date_to > today:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Invalid To Date',
                        'message': 'To Date cannot be in the future.',
                        'type': 'warning',
                        'sticky': False,
                    }
                }
            if self.new_voucher_date_to < exp_date:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Invalid Date Range',
                        'message': 'To Date cannot be earlier than From Date.',
                        'type': 'warning',
                        'sticky': False,
                    }
                }

        target_users = self.new_voucher_user_ids
        user_count = len(target_users)
        exp_type = self.new_voucher_expense_type_id

        if exp_type.job_ids:
            for u in target_users:
                u_jobs = exp_type._get_user_job_positions(user=u)
                if not any(j.id in u_jobs for j in exp_type.job_ids):
                    allowed_names = ", ".join(exp_type.job_ids.mapped('name'))
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': 'Job Position Restricted',
                            'message': f"Expense Type '{exp_type.name}' is only allowed for Job Position(s): {allowed_names}. Employee '{u.name}' is not authorized.",
                            'type': 'danger',
                            'sticky': True,
                        }
                    }

        split_km = round(self.new_voucher_total_km / user_count, 2) if (user_count > 0 and self.new_voucher_is_km) else self.new_voucher_total_km
        days = self.new_voucher_days if exp_type.calculation_type == 'daily' else 1
        user_limits = {}
        for u in target_users:
            user_limits[u.id] = exp_type.get_effective_budget_limit(user=u) * days

        total_budget = sum(user_limits.values())
        has_positive_limits = total_budget > 0 and all(user_limits[u.id] > 0 for u in target_users)

        user_splits = {}
        exceeded_users = []
        if not exp_type.is_km_based and has_positive_limits:
            for u in target_users:
                u_ratio = user_limits[u.id] / total_budget
                u_raw = round(self.new_voucher_amount * u_ratio, 2)
                u_lim = user_limits[u.id]
                if u_raw > u_lim:
                    exceeded_users.append((u, u_raw, u_lim))
                user_splits[u.id] = u_raw
        else:
            raw_split = round(self.new_voucher_amount / user_count, 2) if user_count > 0 else self.new_voucher_amount
            for u in target_users:
                u_lim = user_limits.get(u.id, 0.0)
                if not exp_type.is_km_based and u_lim > 0 and raw_split > u_lim:
                    exceeded_users.append((u, raw_split, u_lim))
                user_splits[u.id] = raw_split

        if not exp_type.is_km_based and exceeded_users and not self.env.context.get('voucher_budget_confirmed'):
            items_str = "".join([f"<li><strong>{u.name}</strong>: Entered share is <strong>₹{raw:,.2f}</strong>, but this voucher can only pass up to allowed budget limit of <strong>₹{lim:,.2f}</strong>.</li>" for u, raw, lim in exceeded_users])
            msg = f"""
            <div class="p-2" style="font-size:13px; color:#1e293b;">
                <p class="mb-2">The entered bill amount exceeds the allowed budget limit for the following person(s):</p>
                <ul class="mb-0 ps-3" style="color:#b91c1c;">
                    {items_str}
                </ul>
            </div>
            """
            wiz = self.env['service.ticket.voucher.budget.confirm.wizard'].create({
                'batch_id': self.id,
                'ticket_id': self.ticket_id.id if self.ticket_id else False,
                'message_html': msg,
            })
            return {
                'name': _('Budget Limit Notice'),
                'type': 'ir.actions.act_window',
                'res_model': 'service.ticket.voucher.budget.confirm.wizard',
                'res_id': wiz.id,
                'view_mode': 'form',
                'target': 'new',
            }

        km_val = self.new_voucher_total_km if exp_type.is_km_based else 0.0
        split_km = round(km_val / user_count, 2) if (user_count > 0 and exp_type.is_km_based) else km_val
        login_user = self.env.user

        for u in target_users:
            dept = u.crm_department_id or (u.crm_job_id and u.crm_job_id.department_id) or False
            other_names = ", ".join([other.name for other in target_users if other.id != u.id and other.id != login_user.id])
            user_rate = exp_type.get_effective_km_rate(user=u) or self.new_voucher_rate_per_km or 0.0
            line_amt = round(split_km * user_rate, 2) if exp_type.is_km_based else user_splits.get(u.id, 0.0)
            self.env['service.ticket.voucher.line'].sudo().create({
                'batch_id': self.id,
                'ticket_id': self.ticket_id.id if self.ticket_id else False,
                'expense_date': exp_date,
                'expense_date_to': self.new_voucher_date_to if (exp_type.is_km_based or exp_type.calculation_type == 'daily') else False,
                'user_id': u.id,
                'submitted_by_user_id': login_user.id,
                'other_employee_names': other_names or '',
                'department_id': dept.id if dept else False,
                'expense_type_id': exp_type.id,
                'is_km_based': exp_type.is_km_based,
                'total_km': split_km if exp_type.is_km_based else 0.0,
                'rate_per_km': user_rate if exp_type.is_km_based else 0.0,
                'description': self.new_voucher_description or '',
                'amount': line_amt,
                'bill_attachment_ids': [(6, 0, self.new_voucher_bill_attachment_ids.ids)] if self.new_voucher_bill_attachment_ids else False,
                'status': 'draft',
            })

        first_emp = target_users[0] if target_users else False
        approver = self.env['service.ticket']._get_voucher_approver_for_employee(first_emp) if first_emp else False

        update_vals = {
            'new_voucher_date': False,
            'new_voucher_date_to': False,
            'new_voucher_expense_type_id': False,
            'new_voucher_user_ids': [(5, 0, 0)],
            'new_voucher_total_km': 0.0,
            'new_voucher_description': False,
            'new_voucher_amount': 0.0,
            'new_voucher_bill_attachment_ids': [(5, 0, 0)],
        }
        if first_emp:
            update_vals['user_id'] = first_emp.id
            if approver:
                update_vals['expense_manager_id'] = approver.id

        self.sudo().write(update_vals)
        self._compute_all_employee_names()
        self._compute_expense_dates()
        self._compute_total_amount()
        return False

    def action_clear_voucher_fields(self):
        self.ensure_one()
        self.sudo().write({
            'new_voucher_date': False,
            'new_voucher_date_to': False,
            'new_voucher_expense_type_id': False,
            'new_voucher_user_ids': [(5, 0, 0)],
            'new_voucher_total_km': 0.0,
            'new_voucher_description': False,
            'new_voucher_amount': 0.0,
            'new_voucher_bill_attachment_ids': [(5, 0, 0)],
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }
    expense_type_id = fields.Many2one('service.ticket.expense.type', string='Expense Type', compute='_compute_batch_summary_fields')
    description = fields.Text(string='Description', compute='_compute_batch_summary_fields')
    is_km_based = fields.Boolean(string='KM Based', compute='_compute_batch_summary_fields')
    total_km = fields.Float(string='Total KM', compute='_compute_batch_summary_fields')
    rate_per_km = fields.Float(string='Rate/KM', compute='_compute_batch_summary_fields')
    amount = fields.Monetary(string='Amount', currency_field='currency_id', compute='_compute_batch_summary_fields')
    reject_reason = fields.Char(string='Reject Reason', compute='_compute_batch_summary_fields')
    bill_file = fields.Binary(string='Bill', compute='_compute_batch_summary_fields')
    bill_filename = fields.Char(string='Bill Filename', compute='_compute_batch_summary_fields')
    bill_preview = fields.Binary(related='bill_file', string='Bill Preview', readonly=True)

    def _compute_batch_summary_fields(self):
        for rec in self:
            first_line = rec.line_ids[:1]
            rec.expense_type_id = first_line.expense_type_id.id if first_line else False
            rec.description = ", ".join(filter(None, rec.line_ids.mapped('description'))) if rec.line_ids else ""
            rec.is_km_based = any(rec.line_ids.mapped('is_km_based'))
            rec.total_km = sum(rec.line_ids.mapped('total_km'))
            rec.rate_per_km = first_line.rate_per_km if first_line else 0.0
            rec.amount = rec.total_amount
            rec.reject_reason = ", ".join(filter(None, rec.line_ids.mapped('reject_reason'))) if rec.line_ids else ""
            rec.bill_file = first_line.bill_file if first_line else False
            rec.bill_filename = first_line.bill_filename if first_line else False


    currency_id = fields.Many2one('res.currency', string='Currency', compute='_compute_currency_id', store=True, readonly=False)

    @api.depends('ticket_id.currency_id')
    def _compute_currency_id(self):
        for rec in self:
            rec.currency_id = rec.ticket_id.currency_id if rec.ticket_id else self.env.company.currency_id

    total_amount = fields.Monetary(compute='_compute_total_amount', string='Total Amount', currency_field='currency_id', store=True)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('partially_approved', 'Partially Approved'),
        ('approved', 'Approved'),
        ('partially_paid', 'Partially Paid'),
        ('paid', 'Paid'),
        ('rejected', 'Rejected'),
    ], string='Status', compute='_compute_status', store=True, default='draft')
    display_status = fields.Selection(related='status', string='Status', readonly=True)
    def _default_expense_manager_id(self):
        emp = self.env.user
        approver = self.env['service.ticket']._get_voucher_approver_for_employee(emp)
        if approver and approver.id not in (1, 2):
            return approver.id
        all_companies = self.env['res.company'].sudo().search([])
        mgr = all_companies.mapped('crm_authorized_expense_manager_ids').filtered(lambda u: u.id not in (1, 2))[:1]
        return mgr.id if mgr else (approver.id if approver else False)

    expense_manager_id = fields.Many2one('res.users', string='Approver', compute='_compute_expense_manager_id', store=True, readonly=False, default=_default_expense_manager_id)
    duplicate_date_warning_html = fields.Html(string="Duplicate / Overlapping Date Warning", compute='_compute_duplicate_date_warning_html', store=False)

    @api.depends('line_ids.expense_date', 'line_ids.expense_date_to', 'line_ids.user_id', 'status')
    def _compute_duplicate_date_warning_html(self):
        for rec in self:
            if not rec.id or rec.status == 'draft' or not rec.line_ids:
                rec.duplicate_date_warning_html = False
                continue

            warnings = []
            seen_pairs = set()
            if rec.ticket_id:
                allowed_ticket_uids = set()
                if rec.ticket_id.engineer_id:
                    allowed_ticket_uids.add(rec.ticket_id.engineer_id.id)
                allowed_ticket_uids.update(rec.ticket_id.supporting_engineer_ids.ids)
                if allowed_ticket_uids:
                    unassigned_emps = []
                    for line in rec.line_ids:
                        if line.user_id and line.user_id.id not in allowed_ticket_uids and line.user_id.name not in unassigned_emps:
                            unassigned_emps.append(line.user_id.name)
                    if unassigned_emps:
                        t_name = rec.ticket_id.ticket_id or rec.ticket_id.name
                        warnings.append(
                            f"<li><b>{', '.join(unassigned_emps)}</b> not assigned on Ticket <b>{t_name}</b> (not Assigned Engineer or Supporting Engineer).</li>"
                        )
            for line in rec.line_ids:
                if not line.user_id or not line.expense_date:
                    continue
                s_dt = line.expense_date
                e_dt = line.expense_date_to or line.expense_date
                earlier_lines = self.env['service.ticket.voucher.line'].sudo().search([
                    ('batch_id', '!=', rec.id),
                    ('batch_id', '!=', False),
                    ('user_id', '=', line.user_id.id),
                    ('status', 'not in', ('draft', 'rejected')),
                    ('expense_date', '<=', e_dt),
                ])
                for other in earlier_lines:
                    o_end = other.expense_date_to or other.expense_date
                    if o_end < s_dt:
                        continue
                    is_earlier = (
                        (other.batch_id.create_date and rec.create_date and other.batch_id.create_date < rec.create_date)
                        or (other.batch_id.create_date == rec.create_date and other.batch_id.id < rec.id)
                    )
                    if not is_earlier:
                        continue
                    pair_key = (line.id, other.batch_id.id)
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)
                    s_str = s_dt.strftime('%d/%m/%Y')
                    e_str = e_dt.strftime('%d/%m/%Y')
                    os_str = other.expense_date.strftime('%d/%m/%Y')
                    oe_str = o_end.strftime('%d/%m/%Y')
                    d_range = s_str if s_str == e_str else f"{s_str} - {e_str}"
                    o_range = os_str if os_str == oe_str else f"{os_str} - {oe_str}"
                    warnings.append(
                        f"<li><b>{line.user_id.name}</b> ({d_range}) overlaps with earlier voucher "
                        f"<b>{other.batch_id.name}</b> ({o_range})</li>"
                    )
            if warnings:
                rec.duplicate_date_warning_html = f'''
                    <div class="alert alert-danger py-2 px-3 mb-3" role="alert" style="border: 1.5px solid #dc2626; background: #fef2f2; color: #991b1b; border-radius: 6px; font-size: 13px;">
                        <div class="fw-bold mb-1"><i class="fa fa-exclamation-circle me-1"></i> Duplicate / Overlapping Expense Date Notice:</div>
                        <ul class="mb-0 ps-3">{"".join(warnings)}</ul>
                    </div>
                '''
            else:
                rec.duplicate_date_warning_html = False
    duplicate_date_warning_html = fields.Html(string="Duplicate / Overlapping Date Warning", compute='_compute_duplicate_date_warning_html', store=False)

    @api.depends('line_ids.expense_date', 'line_ids.expense_date_to', 'line_ids.user_id', 'status')
    def _compute_duplicate_date_warning_html(self):
        for rec in self:
            if not rec.id or rec.status == 'draft' or not rec.line_ids:
                rec.duplicate_date_warning_html = False
                continue

            warnings = []
            seen_pairs = set()
            if rec.ticket_id:
                allowed_ticket_uids = set()
                if rec.ticket_id.engineer_id:
                    allowed_ticket_uids.add(rec.ticket_id.engineer_id.id)
                allowed_ticket_uids.update(rec.ticket_id.supporting_engineer_ids.ids)
                if allowed_ticket_uids:
                    unassigned_emps = []
                    for line in rec.line_ids:
                        if line.user_id and line.user_id.id not in allowed_ticket_uids and line.user_id.name not in unassigned_emps:
                            unassigned_emps.append(line.user_id.name)
                    if unassigned_emps:
                        t_name = rec.ticket_id.ticket_id or rec.ticket_id.name
                        warnings.append(
                            f"<li><b>{', '.join(unassigned_emps)}</b> not assigned on Ticket <b>{t_name}</b> (not Assigned Engineer or Supporting Engineer).</li>"
                        )
            for line in rec.line_ids:
                if not line.user_id or not line.expense_date:
                    continue
                s_dt = line.expense_date
                e_dt = line.expense_date_to or line.expense_date
                earlier_lines = self.env['service.ticket.voucher.line'].sudo().search([
                    ('batch_id', '!=', rec.id),
                    ('batch_id', '!=', False),
                    ('user_id', '=', line.user_id.id),
                    ('status', 'not in', ('draft', 'rejected')),
                    ('expense_date', '<=', e_dt),
                ])
                for other in earlier_lines:
                    o_end = other.expense_date_to or other.expense_date
                    if o_end < s_dt:
                        continue
                    is_earlier = (
                        (other.batch_id.create_date and rec.create_date and other.batch_id.create_date < rec.create_date)
                        or (other.batch_id.create_date == rec.create_date and other.batch_id.id < rec.id)
                    )
                    if not is_earlier:
                        continue
                    pair_key = (line.id, other.batch_id.id)
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)
                    s_str = s_dt.strftime('%d/%m/%Y')
                    e_str = e_dt.strftime('%d/%m/%Y')
                    os_str = other.expense_date.strftime('%d/%m/%Y')
                    oe_str = o_end.strftime('%d/%m/%Y')
                    d_range = s_str if s_str == e_str else f"{s_str} - {e_str}"
                    o_range = os_str if os_str == oe_str else f"{os_str} - {oe_str}"
                    warnings.append(
                        f"<li><b>{line.user_id.name}</b> ({d_range}) overlaps with earlier voucher "
                        f"<b>{other.batch_id.name}</b> ({o_range})</li>"
                    )
            if warnings:
                rec.duplicate_date_warning_html = f'''
                    <div class="alert alert-danger py-2 px-3 mb-3" role="alert" style="border: 1.5px solid #dc2626; background: #fef2f2; color: #991b1b; border-radius: 6px; font-size: 13px;">
                        <div class="fw-bold mb-1"><i class="fa fa-exclamation-circle me-1"></i> Duplicate / Overlapping Expense Date Notice:</div>
                        <ul class="mb-0 ps-3">{"".join(warnings)}</ul>
                    </div>
                '''
            else:
                rec.duplicate_date_warning_html = False

    @api.onchange('user_id')
    def _onchange_user_id_approver(self):
        if self.user_id:
            approver = self.env['service.ticket']._get_voucher_approver_for_employee(self.user_id)
            if approver:
                self.expense_manager_id = approver.id

    @api.depends('user_id', 'line_ids.user_id')
    def _compute_expense_manager_id(self):
        for rec in self:
            emp = rec.user_id or (rec.line_ids[:1].user_id if rec.line_ids else False)
            if emp:
                approver = self.env['service.ticket']._get_voucher_approver_for_employee(emp)
                rec.expense_manager_id = approver or emp.crm_expense_manager_id

    @api.depends('line_ids.amount')
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = sum(rec.line_ids.mapped('amount'))

    total_to_recover = fields.Monetary(
        string='Total to Recover',
        currency_field='currency_id',
        compute='_compute_batch_recovery_totals',
        store=True,
    )
    total_recovered = fields.Monetary(
        string='Total Recovered',
        currency_field='currency_id',
        compute='_compute_batch_recovery_totals',
        store=True,
    )
    total_recovery_balance = fields.Monetary(
        string='Pending Recovery',
        currency_field='currency_id',
        compute='_compute_batch_recovery_totals',
        store=True,
    )
    has_pending_recovery = fields.Boolean(
        string='Has Pending Recovery',
        compute='_compute_batch_recovery_totals',
        store=True,
    )
    has_selected_recoverable_lines = fields.Boolean(
        string='Has Selected Lines for Recovery',
        compute='_compute_has_selected_recoverable_lines',
    )
    employee_pending_recovery_html = fields.Html(
        string='Pending Recovery Alert',
        compute='_compute_employee_pending_recovery_html',
        sanitize=False,
    )

    @api.depends('line_ids.is_selected_for_recovery', 'line_ids.status', 'line_ids.recovery_status')
    def _compute_has_selected_recoverable_lines(self):
        for rec in self:
            rec.has_selected_recoverable_lines = any(
                l.is_selected_for_recovery and l.status in ('paid', 'partially_paid') and l.recovery_status == 'none'
                for l in rec.line_ids
            )

    @api.depends('line_ids.amount_to_recover', 'line_ids.amount_recovered', 'line_ids.recovery_balance')
    def _compute_batch_recovery_totals(self):
        for rec in self:
            lines = rec.line_ids
            rec.total_to_recover = sum(lines.mapped('amount_to_recover'))
            rec.total_recovered = sum(lines.mapped('amount_recovered'))
            rec.total_recovery_balance = sum(lines.mapped('recovery_balance'))
            rec.has_pending_recovery = bool(rec.total_recovery_balance > 0.0)

    def _compute_employee_pending_recovery_html(self):
        for rec in self:
            emp_ids = rec.line_ids.mapped('user_id').ids
            if not emp_ids and rec.user_id:
                emp_ids = [rec.user_id.id]
            if not emp_ids:
                rec.employee_pending_recovery_html = False
                continue

            pending_lines = self.env['service.ticket.voucher.line'].sudo().search([
                ('user_id', 'in', emp_ids),
                ('recovery_status', '=', 'pending'),
                ('batch_id', '!=', rec.id),
            ])
            if not pending_lines:
                rec.employee_pending_recovery_html = False
                continue

            alert_items = []
            for pl in pending_lines:
                b_name = pl.batch_id.name if pl.batch_id else 'Previous Voucher'
                exp_name = pl.expense_type_id.name or 'Expense'
                reason_str = f" - <i>{pl.recovery_reason}</i>" if pl.recovery_reason else ""
                alert_items.append(
                    f"<li><strong>{pl.user_id.name}</strong> has pending excess recovery of "
                    f"<strong>₹{pl.recovery_balance:,.2f}</strong> on voucher <strong>{b_name}</strong> "
                    f"({exp_name}){reason_str}</li>"
                )

            rec.employee_pending_recovery_html = f'''
            <div class="alert alert-warning mb-3 shadow-sm border-start border-4 border-warning p-2 px-3" style="background: #fffbeb; color: #92400e;">
                <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-1">
                    <div class="d-flex align-items-center gap-2">
                        <i class="fa fa-exclamation-triangle fs-5 text-warning"></i>
                        <strong>Outstanding Excess Payment Notice:</strong>
                    </div>
                </div>
                <ul class="mb-0 ps-3 small">
                    {"".join(alert_items)}
                </ul>
            </div>
            '''

    @api.depends('line_ids.status')
    def _compute_status(self):
        for rec in self:
            statuses = set(rec.line_ids.mapped('status'))
            if not statuses or 'draft' in statuses:
                rec.status = 'draft'
            elif all(s == 'paid' for s in statuses):
                rec.status = 'paid'
            elif any(s == 'paid' for s in statuses):
                rec.status = 'partially_paid'
            elif all(s == 'approved' for s in statuses):
                rec.status = 'approved'
            elif all(s == 'rejected' for s in statuses):
                rec.status = 'rejected'
            elif any(s in ('approved', 'rejected') for s in statuses):
                rec.status = 'partially_approved'
            else:
                rec.status = 'submitted'

    def action_submit_batch(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError(_("Please add at least one expense line before submitting."))
            for line in rec.line_ids:
                if not line.amount or line.amount <= 0:
                    raise UserError(_("Each expense line must have a submitted amount greater than 0."))
                if not line.expense_date:
                    raise UserError(_("Please select an expense date for all lines."))
                if line.is_km_based and (not line.total_km or line.total_km <= 0):
                    raise UserError(_("Please enter total KM for KM-based expense '%s'.") % (line.expense_type_id.name or ''))
                line.write({'status': 'submitted'})
            rec._compute_status()
            rec._compute_total_amount()
            emp = rec.user_id or (rec.line_ids[:1].user_id if rec.line_ids else False) or self.env.user
            eff_approver = self.env['service.ticket']._get_voucher_approver_for_employee(emp)
            if eff_approver:
                rec.expense_manager_id = eff_approver.id
                rec.line_ids.write({'expense_manager_id': eff_approver.id})
            approver = rec.expense_manager_id
            if approver and approver.partner_id:
                try:
                    self.env['bus.bus']._sendone(
                        approver.partner_id,
                        'crm_notification',
                        {
                            'title': 'New Voucher Submitted',
                            'message': f"Voucher {rec.name} (₹{rec.total_amount:,.2f}) submitted by {rec.submitted_by_user_id.name or self.env.user.name}.",
                            'model': 'service.ticket.voucher.batch',
                            'res_id': rec.id,
                        }
                    )
                except Exception:
                    pass
        return True

    def _check_voucher_approval_access(self):
        user = self.env.user
        all_companies = self.env['res.company'].sudo().search([])
        global_mgr_ids = all_companies.mapped('crm_authorized_expense_manager_ids').ids
        is_admin_or_global = user._is_admin() or user.has_group('base.group_system') or (user.id in (1, 2)) or (user.id in global_mgr_ids)

        for rec in self:
            is_own = (rec.user_id.id == user.id or (rec.submitted_by_user_id and rec.submitted_by_user_id.id == user.id) or any(l.user_id.id == user.id for l in rec.line_ids))
            if is_own and not (user._is_admin() or user.has_group('base.group_system') or user.id in (1, 2)):
                raise ValidationError(_("Access Denied: You cannot approve your own expense voucher. It must be approved by a Global Expense Manager or Administrator."))

            if is_admin_or_global:
                continue

            if rec.expense_manager_id and rec.expense_manager_id.id == user.id:
                continue

            managed_depts = self.env['hr.department'].sudo().search([
                ('voucher_approval_active', '=', True),
                '|',
                ('voucher_manager_id', '=', user.id),
                ('manager_user_id', '=', user.id),
            ])
            managed_dept_ids = set(managed_depts.ids)
            for md in managed_depts:
                managed_dept_ids.update(md.extra_department_ids.ids)

            voucher_users = rec.user_id | rec.line_ids.mapped('user_id')
            voucher_dept_ids = set()
            for u in voucher_users:
                d = u.crm_department_id or (u.employee_id and u.employee_id.department_id) or (u.crm_job_id and u.crm_job_id.department_id)
                if d:
                    voucher_dept_ids.add(d.id)
            for l in rec.line_ids:
                if l.department_id:
                    voucher_dept_ids.add(l.department_id.id)

            if not (voucher_dept_ids & managed_dept_ids):
                raise ValidationError(_("Access Denied: You are not authorized to approve this voucher."))
        return True



    can_approve = fields.Boolean(compute='_compute_can_approve', string='Can Approve')

    @api.depends_context('uid')
    @api.depends('expense_manager_id', 'user_id', 'submitted_by_user_id', 'line_ids.user_id')
    def _compute_can_approve(self):
        user = self.env.user
        all_companies = self.env['res.company'].sudo().search([])
        global_mgr_ids = all_companies.mapped('crm_authorized_expense_manager_ids').ids
        is_admin_or_global = user._is_admin() or user.has_group('base.group_system') or (user.id in (1, 2)) or (user.id in global_mgr_ids)
        managed_depts = self.env['hr.department'].sudo().search([
            ('voucher_approval_active', '=', True),
            '|',
            ('voucher_manager_id', '=', user.id),
            ('manager_user_id', '=', user.id),
        ])
        managed_dept_ids = set(managed_depts.ids)
        for md in managed_depts:
            managed_dept_ids.update(md.extra_department_ids.ids)

        for rec in self:
            is_own = (rec.user_id.id == user.id or (rec.submitted_by_user_id and rec.submitted_by_user_id.id == user.id) or any(l.user_id.id == user.id for l in rec.line_ids))
            if is_admin_or_global:
                if is_own and not (user._is_admin() or user.has_group('base.group_system') or user.id in (1, 2)):
                    rec.can_approve = False
                else:
                    rec.can_approve = True
            elif is_own:
                rec.can_approve = False
            elif rec.expense_manager_id and rec.expense_manager_id.id == user.id:
                rec.can_approve = True
            elif managed_dept_ids:
                voucher_users = rec.user_id | rec.line_ids.mapped('user_id')
                voucher_dept_ids = set()
                for u in voucher_users:
                    d = u.crm_department_id or (u.employee_id and u.employee_id.department_id) or (u.crm_job_id and u.crm_job_id.department_id)
                    if d:
                        voucher_dept_ids.add(d.id)
                for l in rec.line_ids:
                    if l.department_id:
                        voucher_dept_ids.add(l.department_id.id)
                rec.can_approve = bool(voucher_dept_ids & managed_dept_ids)
            else:
                rec.can_approve = False

    def action_approve(self):
        self._check_voucher_approval_access()
        """ Alias for batch-level approval """
        return self.action_approve_all()

    def action_reject(self):
        """ Opens reject wizard for the batch or rejects all lines """
        line = self.line_ids[:1]
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_reject_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Reject Voucher Submission'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.reject.wizard',
            'view_mode': 'form',
            'view_id': view.id if view else False,
            'target': 'new',
            'context': {
                'default_voucher_line_id': line.id if line else False,
                'default_reject_reason': '',
            },
        }

    def action_preview_bill(self):
        line = self.line_ids.filtered(lambda l: l.bill_file or l.bill_attachment_ids)[:1]
        if not line:
            return False
        return line.action_preview_bill()

    def action_approve_all(self):
        self._check_voucher_approval_access()
        for rec in self:
            rec.line_ids.sudo().write({
                'status': 'approved',
                'expense_manager_id': self.env.user.id,
                'reject_reason': False,
            })
            rec.sudo().write({'expense_manager_id': self.env.user.id})
            rec._compute_status()
            submitter = rec.submitted_by_user_id or rec.user_id
            if submitter and submitter.partner_id:
                msg = rec.message_post(
                    body=f"<b>Voucher Approved</b><br/>"
                         f"Your voucher <b>{rec.name}</b> has been approved by <b>{self.env.user.name}</b>.<br/>"
                         f"Approved Amount: <b>₹ {rec.total_amount:,.2f}</b>",
                    subject=f"Voucher Approved: {rec.name}",
                    partner_ids=[submitter.partner_id.id],
                    message_type='notification',
                    subtype_xmlid='mail.mt_comment',
                )
                if msg:
                    try:
                        msg.sudo().write({'partner_ids': [(4, submitter.partner_id.id)]})
                    except Exception:
                        pass
                try:
                    self.env['bus.bus']._sendone(
                        submitter.partner_id,
                        'crm_notification',
                        {
                            'title': 'Voucher Approved',
                            'message': f"Your voucher {rec.name} was approved (₹ {rec.total_amount:,.2f}).",
                            'model': 'service.ticket.voucher.batch',
                            'res_id': rec.id,
                        }
                    )
                except Exception:
                    pass
                try:
                    self.env['crm.notification'].create_notification(
                        user=submitter,
                        title='Voucher Approved',
                        summary=f"Your voucher {rec.name} was approved by {self.env.user.name}. Approved Amount: ₹ {rec.total_amount:,.2f}",
                        category='voucher',
                        sender=self.env.user,
                        res_model='service.ticket.voucher.batch',
                        res_id=rec.id,
                        record_ref_name=rec.name,
                    )
                except Exception:
                    pass
        self.invalidate_recordset()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Voucher Approved'),
                'message': _('All voucher expenses approved successfully.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }

    def action_reject_all(self):
        self._check_voucher_approval_access()
        self.ensure_one()
        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_reject_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Reject Voucher Submission'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.reject.wizard',
            'view_mode': 'form',
            'view_id': view.id if view else False,
            'target': 'new',
            'context': {
                'default_batch_id': self.id,
                'default_voucher_line_id': False,
                'default_reject_reason': '',
            },
        }

    def action_mark_paid(self):
        self._check_voucher_approval_access()
        for rec in self:
            to_pay = rec.line_ids.filtered(lambda l: l.status not in ('rejected', 'paid'))
            if to_pay:
                to_pay.sudo().write({'status': 'paid'})
            elif rec.line_ids:
                rec.line_ids.filtered(lambda l: l.status != 'rejected').sudo().write({'status': 'paid'})
            rec._compute_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payment Recorded'),
                'message': _('Voucher marked as Paid.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            }
        }

    def action_reset_to_submitted(self):
        """Rollback: Reset all lines in the voucher back to Submitted so manager can re-evaluate."""
        self._check_voucher_approval_access()
        for rec in self:
            if rec.status in ('paid', 'partially_paid'):
                raise UserError(_("Cannot reset a voucher that is already paid or partially paid."))
            rec.line_ids.sudo().write({
                'status': 'submitted',
                'reject_reason': False,
            })
            rec._compute_status()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Voucher Rolled Back'),
                'message': _('Voucher reset to Submitted for re-evaluation.'),
                'type': 'info',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            }
        }

    def action_toggle_select_all_recovery(self):
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda l: l.status in ('paid', 'partially_paid') and l.recovery_status == 'none'
        )
        if not lines:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Paid Expenses'),
                    'message': _('No paid expenses are currently available for recovery on this voucher.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }
        all_selected = all(l.is_selected_for_recovery for l in lines)
        lines.write({'is_selected_for_recovery': not all_selected})
        self.invalidate_recordset(['has_selected_recoverable_lines'])
        self._compute_has_selected_recoverable_lines()
        return not all_selected

    def action_claim_recovery(self):
        self.ensure_one()
        self._check_voucher_approval_access()
        selected_lines = self.line_ids.filtered(
            lambda l: l.is_selected_for_recovery and l.status in ('paid', 'partially_paid') and l.recovery_status == 'none'
        )
        if not selected_lines:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Lines Selected'),
                    'message': _('Please select at least one paid expense line to claim recovery.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }

        wiz = self.env['service.ticket.voucher.batch.recovery.wizard'].sudo().create({
            'batch_id': self.id,
            'reason': '',
            'line_ids': [(0, 0, {
                'voucher_line_id': l.id,
                'paid_amount': l.approved_amount or l.amount or 0.0,
                'recovery_amount': 0.0,
            }) for l in selected_lines],
        })

        view = self.env.ref('custom_crm_extended.view_service_ticket_voucher_batch_recovery_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Claim Excess / Mistake Recovery'),
            'type': 'ir.actions.act_window',
            'res_model': 'service.ticket.voucher.batch.recovery.wizard',
            'view_mode': 'form',
            'res_id': wiz.id,
            'view_id': view.id if view else False,
            'target': 'new',
            'flags': {'mode': 'edit'},
            'context': {
                'form_view_initial_mode': 'edit',
            },
        }

    def action_deduct_pending_recoveries(self):
        """Auto-adjust pending recoveries of employees on this voucher payout."""
        self._check_voucher_approval_access()
        self.ensure_one()
        emp_ids = self.line_ids.mapped('user_id').ids
        if not emp_ids and self.user_id:
            emp_ids = [self.user_id.id]

        pending_lines = self.env['service.ticket.voucher.line'].sudo().search([
            ('user_id', 'in', emp_ids),
            ('recovery_status', '=', 'pending'),
            ('batch_id', '!=', self.id),
        ])
        if not pending_lines:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Recoveries Pending'),
                    'message': _('There are no outstanding recoveries pending for employees on this voucher.'),
                    'type': 'info',
                    'sticky': False,
                }
            }

        total_settled = 0.0
        for pl in pending_lines:
            amount = pl.recovery_balance
            if amount <= 0:
                continue

            rem_deduct = amount
            actual_deducted = 0.0
            for new_line in self.line_ids.filtered(lambda l: l.user_id.id == pl.user_id.id and l.status not in ('rejected', 'paid')):
                if rem_deduct <= 0:
                    break
                curr_amt = max(0.0, (new_line.approved_amount or new_line.amount or 0.0) - (new_line.recovery_deduction or 0.0))
                deduct = min(curr_amt, rem_deduct)
                if deduct > 0:
                    new_line.sudo().write({'recovery_deduction': (new_line.recovery_deduction or 0.0) + deduct})
                    rem_deduct -= deduct
                    actual_deducted += deduct

            if actual_deducted > 0:
                self.env['service.ticket.voucher.recovery.settlement'].create({
                    'voucher_line_id': pl.id,
                    'amount': actual_deducted,
                    'settlement_date': fields.Date.context_today(self),
                    'settlement_type': 'voucher_deduction',
                    'payment_mode': 'other',
                    'reference': f'Adjusted in {self.name}',
                    'notes': f'Deducted from new voucher {self.name}',
                    'settled_by_user_id': self.env.user.id,
                    'linked_batch_id': self.id,
                })
                pl.sudo().write({'amount_recovered': (pl.amount_recovered or 0.0) + actual_deducted})
                if pl.batch_id:
                    pl.batch_id.invalidate_recordset()
                    pl.batch_id._compute_batch_recovery_totals()
                total_settled += actual_deducted

        self.invalidate_recordset()
        self._compute_employee_pending_recovery_html()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Recoveries Adjusted'),
                'message': _('Successfully settled ₹%s from previous excess claims.') % f"{total_settled:,.2f}",
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }

    def action_open_expense_settings(self):
        setting = self.env['expense.setting'].search([], limit=1)
        if not setting:
            setting = self.env['expense.setting'].create({})
        return {
            'name': _('Voucher Management'),
            'type': 'ir.actions.act_window',
            'res_model': 'expense.setting',
            'view_mode': 'form',
            'res_id': setting.id,
            'target': 'current',
        }


class ServiceTicketVoucherRecoverySettlement(models.Model):
    _name = 'service.ticket.voucher.recovery.settlement'
    _description = 'Voucher Excess Recovery Settlement Ledger'
    _order = 'settlement_date desc, id desc'

    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Voucher Line', required=True, ondelete='cascade')
    batch_id = fields.Many2one('service.ticket.voucher.batch', related='voucher_line_id.batch_id', string='Voucher Batch', store=True, readonly=True)
    user_id = fields.Many2one('res.users', related='voucher_line_id.user_id', string='Employee', store=True, readonly=True)
    currency_id = fields.Many2one('res.currency', related='voucher_line_id.currency_id', readonly=True)
    amount = fields.Monetary(string='Amount Recovered', currency_field='currency_id', required=True)
    settlement_date = fields.Date(string='Date', default=fields.Date.context_today, required=True)
    settlement_type = fields.Selection([
        ('direct_payback', 'Direct Payback'),
        ('voucher_deduction', 'Next Voucher Deduction'),
    ], string='Settlement Type', default='direct_payback', required=True)
    payment_mode = fields.Selection([
        ('upi', 'UPI / GPay / PhonePe'),
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer / NEFT'),
        ('other', 'Other'),
    ], string='Payment Mode', default='upi')
    reference = fields.Char(string='Reference / UTR / Note')
    settled_by_user_id = fields.Many2one('res.users', string='Settled By', default=lambda self: self.env.user, readonly=True)
    linked_batch_id = fields.Many2one('service.ticket.voucher.batch', string='Adjusted in Voucher', readonly=True)
    notes = fields.Text(string='Notes')


class ServiceTicketVoucherRecoveryWizard(models.TransientModel):
    _name = 'service.ticket.voucher.recovery.wizard'
    _description = 'Claim Excess Expense Recovery Wizard'

    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Expense Line', required=True)
    batch_id = fields.Many2one('service.ticket.voucher.batch', related='voucher_line_id.batch_id', readonly=True)
    employee_id = fields.Many2one('res.users', related='voucher_line_id.user_id', string='Employee', readonly=True)
    expense_type_name = fields.Char(related='voucher_line_id.expense_type_id.name', string='Expense Type', readonly=True)
    currency_id = fields.Many2one('res.currency', related='voucher_line_id.currency_id', readonly=True)
    paid_amount = fields.Monetary(string='Paid Amount', currency_field='currency_id', readonly=True)
    already_recovered = fields.Monetary(string='Already Recovered', currency_field='currency_id', readonly=True)
    amount_to_recover = fields.Monetary(string='Amount to Recover', currency_field='currency_id', required=True)
    reason = fields.Text(string='Reason / Remark for Recovery', required=True, placeholder="Enter exact reason (e.g. Bill was for ₹1,500, mistakenly paid ₹2,000)...")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line_id = self.env.context.get('default_voucher_line_id')
        if line_id:
            line = self.env['service.ticket.voucher.line'].browse(line_id)
            res['paid_amount'] = line.approved_amount or line.amount or 0.0
            res['already_recovered'] = line.amount_recovered or 0.0
            res['amount_to_recover'] = (line.amount_to_recover - line.amount_recovered) if line.amount_to_recover > line.amount_recovered else 0.0
            res['reason'] = line.recovery_reason or ''
        return res

    def action_confirm_recovery(self):
        self.ensure_one()
        line = self.voucher_line_id
        if not line:
            raise UserError(_("No expense line selected."))
        if line.status not in ('paid', 'partially_paid'):
            raise UserError(_("Recovery can only be claimed on Paid or Partially Paid expenses."))
        
        paid = line.approved_amount or line.amount or 0.0
        if self.amount_to_recover <= 0:
            raise UserError(_("Amount to recover must be greater than ₹0."))
        if self.amount_to_recover > paid:
            raise UserError(_("Amount to recover (₹%s) cannot exceed the paid amount (₹%s).") % (f"{self.amount_to_recover:,.2f}", f"{paid:,.2f}"))

        line.sudo().write({
            'amount_to_recover': self.amount_to_recover,
            'amount_recovered': 0.0,
            'recovery_status': 'pending',
            'recovery_reason': self.reason,
            'is_selected_for_recovery': False,
        })

        if line.batch_id:
            line.batch_id.invalidate_recordset()
            line.batch_id._compute_batch_recovery_totals()
            line.batch_id._compute_status()

        emp = line.user_id
        batch_name = line.batch_id.name if line.batch_id else "Voucher"
        exp_name = line.expense_type_id.name or "Expense"
        if emp and emp.partner_id:
            msg_body = (
                f"<b>Excess Payment Notice</b><br/>"
                f"An excess amount of <b>₹{self.amount_to_recover:,.2f}</b> has been claimed for recovery on "
                f"<b>{batch_name}</b> (Line: {exp_name}).<br/>"
                f"<b>Reason:</b> <i>{self.reason}</i><br/>"
                f"<i>Please arrange to pay back this amount (Cash/UPI) or it will be adjusted in your upcoming voucher.</i>"
            )
            if line.batch_id:
                line.batch_id.message_post(
                    body=msg_body,
                    subject=f"Excess Payment Recovery: {batch_name}",
                    partner_ids=[emp.partner_id.id],
                    message_type='notification',
                    subtype_xmlid='mail.mt_comment',
                )
            try:
                self.env['bus.bus']._sendone(
                    emp.partner_id,
                    'crm_notification',
                    {
                        'title': f'Excess Payment Notice ({batch_name})',
                        'message': f"Excess amount ₹{self.amount_to_recover:,.2f} on {exp_name} flagged for recovery: {self.reason}",
                        'model': 'service.ticket.voucher.batch',
                        'res_id': line.batch_id.id if line.batch_id else False,
                    }
                )
            except Exception:
                pass
            try:
                self.env['crm.notification'].create_notification(
                    user=emp,
                    title=f'Excess Payment Notice: {batch_name}',
                    summary=f"Excess payment of ₹{self.amount_to_recover:,.2f} on {exp_name} was marked for recovery by {self.env.user.name}. Reason: {self.reason}",
                    category='voucher',
                    sender=self.env.user,
                    res_model='service.ticket.voucher.batch',
                    res_id=line.batch_id.id if line.batch_id else False,
                    record_ref_name=batch_name,
                )
            except Exception:
                pass

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Excess Recovery Claimed'),
                'message': _('Recovery of ₹%s has been recorded and employee notified.') % f"{self.amount_to_recover:,.2f}",
                'type': 'warning',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }


class ServiceTicketVoucherPaybackWizard(models.TransientModel):
    _name = 'service.ticket.voucher.payback.wizard'
    _description = 'Record Employee Excess Payback'

    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Expense Line', required=True)
    batch_id = fields.Many2one('service.ticket.voucher.batch', related='voucher_line_id.batch_id', readonly=True)
    employee_id = fields.Many2one('res.users', related='voucher_line_id.user_id', string='Employee', readonly=True)
    currency_id = fields.Many2one('res.currency', related='voucher_line_id.currency_id', readonly=True)
    pending_balance = fields.Monetary(string='Pending Recovery Balance', currency_field='currency_id', readonly=True)
    amount = fields.Monetary(string='Amount Paid Back', currency_field='currency_id', required=True)
    payment_mode = fields.Selection([
        ('upi', 'UPI / GPay / PhonePe'),
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer / NEFT'),
        ('other', 'Other'),
    ], string='Payment Mode', default='upi', required=True)
    reference = fields.Char(string='Reference / UTR / Note', placeholder='e.g. UPI Ref No / Cash receipt...')
    notes = fields.Text(string='Remark')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line_id = self.env.context.get('default_voucher_line_id')
        if line_id:
            line = self.env['service.ticket.voucher.line'].browse(line_id)
            res['pending_balance'] = line.recovery_balance or 0.0
            res['amount'] = line.recovery_balance or 0.0
        return res

    def action_confirm_payback(self):
        self.ensure_one()
        line = self.voucher_line_id
        if not line:
            raise UserError(_("No expense line selected."))
        if self.amount <= 0:
            raise UserError(_("Paid back amount must be greater than ₹0."))
        if self.amount > line.recovery_balance:
            raise UserError(_("Amount cannot exceed the pending balance of ₹%s.") % f"{line.recovery_balance:,.2f}")

        self.env['service.ticket.voucher.recovery.settlement'].create({
            'voucher_line_id': line.id,
            'amount': self.amount,
            'settlement_date': fields.Date.context_today(self),
            'settlement_type': 'direct_payback',
            'payment_mode': self.payment_mode,
            'reference': self.reference,
            'notes': self.notes,
            'settled_by_user_id': self.env.user.id,
        })

        new_recovered = (line.amount_recovered or 0.0) + self.amount
        line.sudo().write({'amount_recovered': new_recovered})
        if line.batch_id:
            line.batch_id.invalidate_recordset()
            line.batch_id._compute_batch_recovery_totals()

        emp = line.user_id
        batch_name = line.batch_id.name if line.batch_id else "Voucher"
        mode_label = dict(self._fields['payment_mode'].selection).get(self.payment_mode, self.payment_mode)
        if emp and emp.partner_id:
            msg_body = (
                f"<b>Payback Received & Confirmed</b><br/>"
                f"An amount of <b>₹{self.amount:,.2f}</b> paid back via <b>{mode_label}</b> "
                f"(Ref: {self.reference or 'N/A'}) for <b>{batch_name}</b> has been received and verified by <b>{self.env.user.name}</b>.<br/>"
                f"<b>Remaining Balance:</b> ₹{line.recovery_balance:,.2f}"
            )
            if line.batch_id:
                line.batch_id.message_post(
                    body=msg_body,
                    subject=f"Payback Confirmed: {batch_name}",
                    partner_ids=[emp.partner_id.id],
                    message_type='notification',
                    subtype_xmlid='mail.mt_comment',
                )
            try:
                self.env['bus.bus']._sendone(
                    emp.partner_id,
                    'crm_notification',
                    {
                        'title': f'Payback Confirmed ({batch_name})',
                        'message': f"Payback of ₹{self.amount:,.2f} received. Remaining recovery balance: ₹{line.recovery_balance:,.2f}",
                        'model': 'service.ticket.voucher.batch',
                        'res_id': line.batch_id.id if line.batch_id else False,
                    }
                )
            except Exception:
                pass

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payback Recorded'),
                'message': _('Successfully recorded ₹%s payback from %s.') % (f"{self.amount:,.2f}", emp.name or 'employee'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }

class ServiceTicketVoucherBatchRecoveryWizard(models.TransientModel):
    _name = 'service.ticket.voucher.batch.recovery.wizard'
    _description = 'Claim Recovery for Selected Lines'

    batch_id = fields.Many2one('service.ticket.voucher.batch', string='Voucher', required=False)
    reason = fields.Text(string='Reason / Remark', required=False, placeholder="Enter common reason (applied to all selected lines unless custom line reason is entered)...")
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    line_ids = fields.One2many('service.ticket.voucher.batch.recovery.wizard.line', 'wizard_id', string='Selected Lines', readonly=False)
    total_recovery_amount = fields.Monetary(
        string='Total Recovery',
        currency_field='currency_id',
        compute='_compute_total_recovery_amount',
    )

    @api.depends('line_ids.recovery_amount')
    def _compute_total_recovery_amount(self):
        for rec in self:
            rec.total_recovery_amount = sum(l.recovery_amount or 0.0 for l in rec.line_ids)

    def action_confirm_recovery(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No lines selected for recovery."))

        has_common_reason = bool((self.reason or '').strip())
        for w_line in self.line_ids:
            if (w_line.recovery_amount or 0.0) <= 0:
                raise UserError(_("Recovery amount must be greater than zero for all lines."))
            if w_line.recovery_amount > w_line.paid_amount:
                raise UserError(_("Recovery amount for %s (₹%s) cannot exceed paid amount (₹%s).") % (
                    w_line.line_summary,
                    f"{w_line.recovery_amount:,.2f}",
                    f"{w_line.paid_amount:,.2f}",
                ))
            if not has_common_reason and not (w_line.custom_reason or '').strip():
                raise UserError(_("Please provide a Common Reason at the top or a Reject Reason for each selected line."))

        summary_lines = []
        for w_line in self.line_ids:
            v_line = w_line.voucher_line_id
            eff_reason = (w_line.custom_reason or '').strip() or (self.reason or '').strip() or "Excess recovery claimed"
            v_line.sudo().write({
                'amount_to_recover': w_line.recovery_amount,
                'amount_recovered': 0.0,
                'recovery_status': 'pending',
                'recovery_reason': eff_reason,
                'is_selected_for_recovery': False,
            })
            summary_lines.append(f"• {v_line.user_id.name}: ₹{w_line.recovery_amount:,.2f} ({eff_reason})")

        batch_to_update = self.batch_id or (self.line_ids[0].voucher_line_id.batch_id if self.line_ids else False)
        msg = f"<b>Excess Payment Recovered (₹{self.total_recovery_amount:,.2f})</b><br/>" \
              f"<b>Reason:</b> {self.reason}<br/>" + "<br/>".join(summary_lines)
        if batch_to_update:
            batch_to_update.message_post(body=msg, subtype_xmlid='mail.mt_note')

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Recovery Recorded'),
                'message': _('Successfully recovered ₹%s across %d lines.') % (f"{self.total_recovery_amount:,.2f}", len(self.line_ids)),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }


class ServiceTicketVoucherBatchRecoveryWizardLine(models.TransientModel):
    _name = 'service.ticket.voucher.batch.recovery.wizard.line'
    _description = 'Batch Recovery Wizard Line'

    wizard_id = fields.Many2one('service.ticket.voucher.batch.recovery.wizard', string='Wizard', required=True, ondelete='cascade')
    voucher_line_id = fields.Many2one('service.ticket.voucher.line', string='Expense Line', required=True)
    employee_id = fields.Many2one(related='voucher_line_id.user_id', string='Employee', readonly=True)
    expense_type_id = fields.Many2one(related='voucher_line_id.expense_type_id', string='Expense Type', readonly=True)
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    submitted_amount = fields.Monetary(related='voucher_line_id.amount', string='Submitted Amount', readonly=True)
    paid_amount = fields.Monetary(string='Paid Amount', currency_field='currency_id', readonly=True)
    recovery_amount = fields.Monetary(string='Amount', currency_field='currency_id', required=True, readonly=False)
    custom_reason = fields.Char(string='Reject Reason')
    custom_reason_display = fields.Char(string='Reject Reason', compute='_compute_custom_reason_display')
    custom_reason_trimmed = fields.Char(string='Reject Reason', compute='_compute_custom_reason_display')
    line_summary = fields.Char(compute='_compute_line_summary', string='Selected Expense')

    def action_open_line_reason_dialog(self):
        return False

    @api.depends('custom_reason')
    def _compute_custom_reason_display(self):
        for rec in self:
            raw = (rec.custom_reason or '').strip()
            if raw:
                clean = " ".join(raw.split())
                disp = (clean[:25] + '...') if len(clean) > 25 else clean
                rec.custom_reason_display = disp
                rec.custom_reason_trimmed = disp
            else:
                rec.custom_reason_display = '+ Add Reason'
                rec.custom_reason_trimmed = '+ Add Reason'

    @api.depends('custom_reason')
    def _compute_custom_reason_trimmed(self):
        for rec in self:
            raw = (rec.custom_reason or '').strip()
            if raw:
                clean = " ".join(raw.split())
                rec.custom_reason_trimmed = (clean[:22] + '...') if len(clean) > 22 else clean
            else:
                rec.custom_reason_trimmed = ''

    @api.depends('employee_id.name', 'expense_type_id.name', 'paid_amount', 'currency_id')
    def _compute_line_summary(self):
        for rec in self:
            emp = rec.employee_id.name or 'Employee'
            exp = rec.expense_type_id.name or 'Expense'
            rec.line_summary = f"{emp} ({exp} - Paid ₹ {rec.paid_amount:,.2f})"



