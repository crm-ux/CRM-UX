# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta


class CrmTaskManagement(models.Model):
    _name = 'crm.task.management'
    _description = 'Task Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_deadline asc, id desc'

    def init(self):
        super().init()
        # Clean Odoo ORM: ensure all series tasks have is_recurring=True
        series_tasks = self.sudo().search([
            ('recurring_group_id', '!=', False),
            ('is_recurring', '=', False),
        ])
        for task in series_tasks:
            task.write({
                'is_recurring': True,
                'recurrence_period': task.recurrence_period or 'monthly',
            })

    name = fields.Char(string='Task Title', required=True, tracking=True)
    assigned_to_id = fields.Many2one('res.users', string='Assigned Employee', required=True, tracking=True)
    assigned_by_id = fields.Many2one('res.users', string='Assigned By', default=lambda self: self.env.user, readonly=True, tracking=True)
    date_assigned = fields.Datetime(string='Assigned Date', default=fields.Datetime.now, readonly=True, tracking=True)
    date_deadline = fields.Date(string='Deadline / Target Date', tracking=True)

    # Optional Multi-Company Scope
    company_id = fields.Many2one('res.company', string='Company', tracking=True)

    # Entity Linking (Optional)
    related_model = fields.Selection([
        ('crm.lead', 'Lead / Opportunity'),
        ('sale.order', 'Quotation / Sale Order'),
        ('res.partner', 'Customer / Contact'),
        ('equipment.master', 'Equipment Master'),
        ('service.ticket', 'Service Ticket'),
        ('amc.contract', 'AMC Contract'),
    ], string='Related Entity', tracking=True)
    related_res_id = fields.Integer(string='Related Record ID', tracking=True)
    related_record_display = fields.Char(string='Related Record', compute='_compute_related_record_display', store=True)

    # Specific Many2ones for clean UI selection
    lead_id = fields.Many2one('crm.lead', string='Linked Lead')
    order_id = fields.Many2one('sale.order', string='Linked Quotation')
    partner_id = fields.Many2one('res.partner', string='Linked Customer')
    equipment_id = fields.Many2one('equipment.master', string='Linked Equipment')
    ticket_id = fields.Many2one('service.ticket', string='Linked Service Ticket')
    amc_id = fields.Many2one('amc.contract', string='Linked AMC Contract')

    # Recurrence & Series Tracking
    is_recurring = fields.Boolean(string='Recurring Task', default=False, tracking=True)
    recurrence_period = fields.Selection([
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('yearly', 'Yearly'),
    ], string='Repeat Every', default='monthly', tracking=True)
    recurrence_end_date = fields.Date(string='Repeat Until', tracking=True)
    recurring_group_id = fields.Char(string='Recurring Series Group ID', index=True)

    # Sequential Task Delivery (Unlocks for employee only when prior task is Done)
    is_unlocked = fields.Boolean(string='Is Active / Unlocked', default=True, tracking=True)

    # Work Instructions & Attachments (Supports 1 or N bulk attachments)
    instructions = fields.Text(string='Work Details / Instructions')
    attachment_name = fields.Char(string='Attachment Name')
    attachment_file = fields.Binary(string='Attachment', attachment=True)
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'crm_task_management_ir_attachment_rel',
        'task_id',
        'attachment_id',
        string='Attachments'
    )
    task_attachment_ids = fields.One2many(
        'crm.task.attachment',
        'task_id',
        string='Task Attachments'
    )

    # Employee Action & Reporting
    state = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('complaint', 'Issue / Complaint'),
    ], string='Status', default='pending', required=True, tracking=True)

    completion_remarks = fields.Html(string='Work Completion Remarks', sanitize=False)
    complaint_notes = fields.Text(string='Complaint / Issue Faced', tracking=True)

    # Color index for Calendar Event strip matching exact status:
    # 1: Amber / Gold (Pending)
    # 2: Vibrant Blue (In Progress)
    # 10: Emerald Green (Done)
    # 9: Crimson Red (Issue / Complaint)
    task_color = fields.Integer(string='Task Color', compute='_compute_task_color', store=True)

    @api.depends('state')
    def _compute_task_color(self):
        color_map = {
            'pending': 1,      # Amber / Gold
            'in_progress': 2,  # Vibrant Blue
            'done': 10,        # Emerald Green
            'complaint': 9,    # Crimson Red
        }
        for rec in self:
            rec.task_color = color_map.get(rec.state, 1)

    # Permission flag for assigner/manager-level fields
    can_edit_manager_fields = fields.Boolean(
        string='Can Edit Assigner Fields',
        compute='_compute_can_edit_manager_fields'
    )

    @api.depends('related_model', 'lead_id', 'order_id', 'partner_id', 'equipment_id', 'ticket_id', 'amc_id')
    def _compute_related_record_display(self):
        for rec in self:
            label = ''
            if rec.related_model == 'crm.lead' and rec.lead_id:
                partner_str = f" - {rec.lead_id.partner_id.name}" if rec.lead_id.partner_id else ""
                label = f"{rec.lead_id.name or f'Lead #{rec.lead_id.id}'}{partner_str}"
                rec.related_res_id = rec.lead_id.id
            elif rec.related_model == 'sale.order' and rec.order_id:
                partner_str = f" - {rec.order_id.partner_id.name}" if rec.order_id.partner_id else ""
                label = f"{rec.order_id.name or f'Quote #{rec.order_id.id}'}{partner_str}"
                rec.related_res_id = rec.order_id.id
            elif rec.related_model == 'res.partner' and rec.partner_id:
                label = rec.partner_id.display_name or rec.partner_id.name or f"Customer #{rec.partner_id.id}"
                rec.related_res_id = rec.partner_id.id
            elif rec.related_model == 'equipment.master' and rec.equipment_id:
                eq_no = rec.equipment_id.equipment_id or rec.equipment_id.serial_no or f"EQ #{rec.equipment_id.id}"
                partner_str = f" - {rec.equipment_id.partner_id.name}" if rec.equipment_id.partner_id else ""
                label = f"{eq_no}{partner_str}"
                rec.related_res_id = rec.equipment_id.id
            elif rec.related_model == 'service.ticket' and rec.ticket_id:
                tck_no = rec.ticket_id.ticket_id or rec.ticket_id.name or f"Ticket #{rec.ticket_id.id}"
                partner_str = f" - {rec.ticket_id.partner_id.name}" if rec.ticket_id.partner_id else ""
                label = f"{tck_no}{partner_str}"
                rec.related_res_id = rec.ticket_id.id
            elif rec.related_model == 'amc.contract' and rec.amc_id:
                amc_no = rec.amc_id.contract_id or rec.amc_id.name or f"AMC #{rec.amc_id.id}"
                partner_str = f" - {rec.amc_id.partner_id.name}" if rec.amc_id.partner_id else ""
                label = f"{amc_no}{partner_str}"
                rec.related_res_id = rec.amc_id.id
            rec.related_record_display = label

    @api.onchange('related_model')
    def _onchange_related_model(self):
        # Clear fields when entity type changes
        self.lead_id = False
        self.order_id = False
        self.partner_id = False
        self.equipment_id = False
        self.ticket_id = False
        self.amc_id = False
        self.related_res_id = 0

    @api.depends('assigned_to_id', 'assigned_by_id', 'create_uid')
    def _compute_can_edit_manager_fields(self):
        current_user = self.env.user
        is_admin = (
            current_user.has_group('base.group_system') or 
            current_user.has_group('base.group_erp_manager') or 
            current_user.id in (1, 2)
        )
        for record in self:
            if is_admin:
                record.can_edit_manager_fields = True
                continue
            # The person who assigned the task or created the task can always edit
            assigner_id = record.assigned_by_id.id if record.assigned_by_id else False
            creator_id = record.create_uid.id if record.create_uid else False
            if current_user.id in (assigner_id, creator_id):
                record.can_edit_manager_fields = True
                continue
            # Senior managers/supervisors of the assignee can edit
            subordinates = current_user._get_all_subordinates().ids if hasattr(current_user, '_get_all_subordinates') else []
            if record.assigned_to_id and record.assigned_to_id.id in subordinates:
                record.can_edit_manager_fields = True
                continue
            # Assigned employee CANNOT change deadline or task instructions
            record.can_edit_manager_fields = False

    @api.model_create_multi
    def create(self, vals_list):
        records = super(CrmTaskManagement, self).create(vals_list)
        for rec in records:
            if rec.assigned_to_id and rec.assigned_to_id.partner_id:
                partner_id = rec.assigned_to_id.partner_id.id
                body_msg = (
                    f"<b>New Task Assigned</b><br/>"
                    f"Task <b>{rec.name}</b> has been assigned to you by <b>{self.env.user.name}</b>.<br/>"
                    f"Instructions: {rec.instructions or 'No additional instructions.'}"
                )
                try:
                    self.env['mail.message'].sudo().create({
                        'model': 'crm.task.management',
                        'res_id': rec.id,
                        'record_name': rec.name,
                        'subject': f"New Task: {rec.name}",
                        'body': body_msg,
                        'message_type': 'notification',
                        'author_id': self.env.user.partner_id.id,
                        'partner_ids': [(6, 0, [partner_id])],
                    })
                except Exception:
                    try:
                        msg = rec.message_post(
                            body=body_msg,
                            subject=f"New Task: {rec.name}",
                            partner_ids=[partner_id],
                            message_type='notification',
                            subtype_xmlid='mail.mt_comment',
                        )
                        if msg:
                            msg.sudo().write({'partner_ids': [(4, partner_id)]})
                    except Exception:
                        pass
                try:
                    self.env['bus.bus']._sendone(
                        rec.assigned_to_id.partner_id,
                        'simple_notification',
                        {
                            'title': 'New Task Assigned',
                            'message': f"Task \"{rec.name}\" has been assigned to you by {self.env.user.name}.",
                            'type': 'info',
                            'sticky': False,
                        }
                    )
                except Exception:
                    pass
                try:
                    self.env['bus.bus']._sendone(
                        rec.assigned_to_id.partner_id,
                        'crm_notification',
                        {
                            'title': 'New Task Assigned',
                            'message': f"Task {rec.name} assigned to you.",
                            'model': 'crm.task.management',
                            'res_id': rec.id,
                        }
                    )
                except Exception:
                    pass
                try:
                    self.env['crm.notification'].create_notification(
                        user=rec.assigned_to_id,
                        title=f'New Task: {rec.name}',
                        summary=f"Task assigned by {self.env.user.name}. Instructions: {rec.instructions or 'No additional instructions.'}",
                        category='task',
                        sender=self.env.user,
                        res_model='crm.task.management',
                        res_id=rec.id,
                        record_ref_name=rec.name,
                    )
                except Exception:
                    pass
        return records

    def write(self, vals):
        manager_fields = {'name', 'assigned_to_id', 'date_deadline', 'instructions', 'attachment_file', 'attachment_name', 'attachment_ids', 'task_attachment_ids', 'related_model'}
        if any(f in vals for f in manager_fields):
            current_user = self.env.user
            is_admin = current_user.has_group('base.group_system') or current_user.has_group('base.group_erp_manager') or current_user.id in (1, 2)
            if not is_admin:
                for record in self:
                    if not record.can_edit_manager_fields:
                        raise UserError(_("You are not authorized to modify task instructions, title, or deadline. Only the task assigner or senior manager can change these details."))

        # Validation: Task deadline cannot be set to a date earlier than its assigned date
        if 'date_deadline' in vals and vals['date_deadline']:
            deadline_str = str(vals['date_deadline'])[:10]
            new_deadline = fields.Date.from_string(deadline_str)
            for record in self:
                if record.date_assigned:
                    assigned_date = record.date_assigned.date()
                    if new_deadline < assigned_date:
                        raise UserError(_(
                            "Cannot reschedule task to %s. Target deadline cannot be earlier than the task assignment date (%s)."
                        ) % (new_deadline.strftime('%d/%m/%Y'), assigned_date.strftime('%d/%m/%Y')))

        old_assignees = {rec.id: rec.assigned_to_id.id for rec in self} if vals.get('assigned_to_id') else {}
        res = super(CrmTaskManagement, self).write(vals)

        # Notify new assignee if task is re-assigned
        if 'assigned_to_id' in vals and vals.get('assigned_to_id'):
            for rec in self:
                if rec.assigned_to_id and rec.assigned_to_id.partner_id:
                    partner_id = rec.assigned_to_id.partner_id.id
                    body_msg = (
                        f"<b>New Task Assigned</b><br/>"
                        f"Task <b>{rec.name}</b> has been assigned to you by <b>{self.env.user.name}</b>.<br/>"
                        f"Instructions: {rec.instructions or 'No additional instructions.'}"
                    )
                    # 1. Guarantee mail.message record in DB with partner_ids
                    try:
                        self.env['mail.message'].sudo().create({
                            'model': 'crm.task.management',
                            'res_id': rec.id,
                            'record_name': rec.name,
                            'subject': f"New Task: {rec.name}",
                            'body': body_msg,
                            'message_type': 'notification',
                            'author_id': self.env.user.partner_id.id,
                            'partner_ids': [(6, 0, [partner_id])],
                        })
                    except Exception:
                        try:
                            msg = rec.message_post(
                                body=body_msg,
                                subject=f"New Task: {rec.name}",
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
                            rec.assigned_to_id.partner_id,
                            'simple_notification',
                            {
                                'title': 'New Task Assigned',
                                'message': f"Task \"{rec.name}\" has been assigned to you by {self.env.user.name}.",
                                'type': 'info',
                                'sticky': False,
                            }
                        )
                    except Exception:
                        pass

                    # 3. Custom CRM Notification Bus Event
                    try:
                        self.env['bus.bus']._sendone(
                            rec.assigned_to_id.partner_id,
                            'crm_notification',
                            {
                                'title': 'New Task Assigned',
                                'message': f"Task {rec.name} assigned to you.",
                                'model': 'crm.task.management',
                                'res_id': rec.id,
                            }
                        )
                    except Exception:
                        pass

                    # 4. Master Notification Record
                    try:
                        self.env['crm.notification'].create_notification(
                            user=rec.assigned_to_id,
                            title=f'New Task: {rec.name}',
                            summary=f"Task assigned by {self.env.user.name}. Instructions: {rec.instructions or 'No additional instructions.'}",
                            category='task',
                            sender=self.env.user,
                            res_model='crm.task.management',
                            res_id=rec.id,
                            record_ref_name=rec.name,
                        )
                    except Exception:
                        pass

        # Handle Sequential Task Unlock, Recurrence, and notify assigner on completion
        if 'state' in vals and vals['state'] == 'done':
            for rec in self:
                if rec.assigned_by_id and rec.assigned_by_id.id != self.env.user.id and rec.assigned_by_id.partner_id:
                        rec.message_post(
                            body=f"<b>Task Completed</b><br/>"
                                 f"Task <b>{rec.name}</b> has been completed by <b>{self.env.user.name}</b>.<br/>"
                                 f"Notes: {rec.completion_notes or 'Completed successfully.'}",
                            subject=f"Task Completed: {rec.name}",
                            partner_ids=[rec.assigned_by_id.partner_id.id],
                            message_type='notification',
                            subtype_xmlid='mail.mt_comment',
                        )
                        try:
                            self.env['crm.notification'].create_notification(
                                user=rec.assigned_by_id,
                                title=f'Task Completed: {rec.name}',
                                summary=f"Task completed by {self.env.user.name}. Notes: {rec.completion_notes or 'Completed successfully.'}",
                                category='task',
                                sender=self.env.user,
                                res_model='crm.task.management',
                                res_id=rec.id,
                                record_ref_name=rec.name,
                            )
                        except Exception:
                            pass
                # 1. Unlock next pending task for this assignee if any was queued
                next_task = self.search([
                    ('assigned_to_id', '=', rec.assigned_to_id.id),
                    ('state', '=', 'pending'),
                    ('is_unlocked', '=', False),
                    ('id', '!=', rec.id)
                ], order='date_deadline asc, id asc', limit=1)
                if next_task:
                    next_task.write({'is_unlocked': True})

        return res

    def _generate_future_recurring_occurrences(self):
        """Generates future occurrences for this recurring task if they do not exist already."""
        self.ensure_one()
        if not self.is_recurring or not self.date_deadline:
            return

        if not self.recurring_group_id:
            series_id = f"SERIES_{self.id}_{self.date_deadline.strftime('%Y%m%d')}"
            self.sudo().write({'recurring_group_id': series_id})

        end_date = fields.Date.from_string(str(self.date_deadline)[:10])
        today = fields.Date.today()
        cycle = self.recurrence_period or 'monthly'

        current_date = today
        count = 0
        while count < 60:
            if cycle == 'daily':
                current_date = current_date + relativedelta(days=1)
            elif cycle == 'weekly':
                current_date = current_date + relativedelta(weeks=1)
            elif cycle == 'yearly':
                current_date = current_date + relativedelta(years=1)
            else:
                current_date = current_date + relativedelta(months=1)

            if current_date > end_date:
                break

            existing = self.sudo().search_count([
                ('assigned_to_id', '=', self.assigned_to_id.id),
                ('name', '=', self.name),
                ('date_deadline', '=', current_date),
            ])
            if not existing:
                self.sudo().create({
                    'name': self.name,
                    'assigned_to_id': self.assigned_to_id.id,
                    'assigned_by_id': self.assigned_by_id.id if self.assigned_by_id else self.env.user.id,
                    'date_assigned': fields.Datetime.now(),
                    'date_deadline': current_date,
                    'instructions': self.instructions or '',
                    'attachment_name': self.attachment_name or '',
                    'attachment_file': self.attachment_file or False,
                    'company_id': self.company_id.id if self.company_id else False,
                    'related_model': self.related_model or False,
                    'lead_id': self.lead_id.id if self.lead_id else False,
                    'order_id': self.order_id.id if self.order_id else False,
                    'partner_id': self.partner_id.id if self.partner_id else False,
                    'equipment_id': self.equipment_id.id if self.equipment_id else False,
                    'ticket_id': self.ticket_id.id if self.ticket_id else False,
                    'amc_id': self.amc_id.id if self.amc_id else False,
                    'is_recurring': True,
                    'recurrence_period': cycle,
                    'recurring_group_id': self.recurring_group_id,
                    'is_unlocked': True,
                    'state': 'pending',
                })
            count += 1

    @api.model
    @api.model
    def action_auto_generate_all_recurring(self, *args):
        """Finds all recurring tasks that don't have future occurrences yet and creates them."""
        recurring_tasks = self.sudo().search([
            ('is_recurring', '=', True),
            ('date_deadline', '!=', False),
            ('recurrence_period', '!=', False),
        ])
        for task in recurring_tasks:
            task._generate_future_recurring_occurrences()
        return True

    # Computed property to check if current user is the assigned worker
    is_current_assigned_user = fields.Boolean(
        string='Is Assigned User',
        compute='_compute_is_current_assigned_user',
        compute_sudo=True
    )

    def _compute_is_current_assigned_user(self):
        current_uid = self.env.uid
        for rec in self:
            rec.is_current_assigned_user = bool(rec.assigned_to_id and rec.assigned_to_id.id == current_uid)

    def action_start_work(self):
        """Assigned employee starts work on the task."""
        self.ensure_one()
        current_user = self.env.user
        if self.assigned_to_id.id != current_user.id:
            raise UserError(_("Only the assigned employee (%s) can start work on this task.") % (self.assigned_to_id.name or "assignee"))
        self.write({'state': 'in_progress'})
        return True

    def action_set_to_pending(self):
        """Move back to Pending stage."""
        self.ensure_one()
        current_user = self.env.user
        if self.assigned_to_id.id != current_user.id:
            raise UserError(_("Only the assigned employee (%s) can move this task back to Pending.") % (self.assigned_to_id.name or "assignee"))
        self.write({'state': 'pending'})
        return True

    def action_resume_work(self):
        """Move back from Done or Issue to In Progress."""
        self.ensure_one()
        current_user = self.env.user
        if self.assigned_to_id.id != current_user.id:
            raise UserError(_("Only the assigned employee (%s) can move this task back to In Progress.") % (self.assigned_to_id.name or "assignee"))
        self.write({'state': 'in_progress'})
        return True

    def action_mark_done(self):
        """Assigned employee marks task as Done."""
        self.ensure_one()
        current_user = self.env.user
        if self.assigned_to_id.id != current_user.id:
            raise UserError(_("Only the assigned employee (%s) can mark this task as Done.") % (self.assigned_to_id.name or "assignee"))
        self.write({'state': 'done'})
        return True

    def action_report_issue(self):
        """Assigned employee reports an issue or bottleneck faced on the task."""
        self.ensure_one()
        current_user = self.env.user
        if self.assigned_to_id.id != current_user.id:
            raise UserError(_("Only the assigned employee (%s) can report an issue on this task.") % (self.assigned_to_id.name or "assignee"))
        self.write({'state': 'complaint'})
        return True

    def action_reopen_task(self):
        """Reopen a completed or issue task back to in-progress."""
        self.ensure_one()
        if not self.can_edit_manager_fields:
            raise UserError(_("Only the assigner or manager can reopen this task."))
        self.write({'state': 'in_progress'})
        return True

    def action_cancel_task(self):
        """Assigner or manager cancels / revokes this task."""
        self.ensure_one()
        if not self.can_edit_manager_fields:
            raise UserError(_("Only the task assigner, senior manager, or admin can cancel or revoke this task."))
        # Delete related notifications / activities
        self.env['mail.message'].sudo().search([
            ('model', '=', 'crm.task.management'),
            ('res_id', '=', self.id),
        ]).unlink()
        self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'crm.task.management'),
            ('res_id', '=', self.id),
        ]).unlink()
        return self.unlink()

    def action_finish_entire_series(self):
        """Marks this task as Done and completes the whole series by removing remaining future pending tasks."""
        self.ensure_one()
        current_user = self.env.user
        is_admin = current_user.has_group('base.group_system') or current_user.has_group('base.group_erp_manager') or current_user.id in (1, 2)
        if not is_admin and not self.can_edit_manager_fields:
            raise UserError(_("Only the task assigner, senior manager, or admin can finish the recurring series early."))

        # 1. Mark current task as Done
        self.sudo().write({'state': 'done', 'is_recurring': False})

        # 2. Remove all future pending tasks for this series
        if self.recurring_group_id:
            domain = [
                ('recurring_group_id', '=', self.recurring_group_id),
                ('state', '=', 'pending'),
                ('id', '!=', self.id),
            ]
        else:
            domain = [
                ('assigned_to_id', '=', self.assigned_to_id.id),
                ('name', '=', self.name),
                ('state', '=', 'pending'),
                ('id', '!=', self.id),
            ]
        if self.date_deadline:
            domain.append(('date_deadline', '>=', self.date_deadline))

        future_tasks = self.sudo().search(domain)
        count = len(future_tasks)
        if future_tasks:
            future_tasks.unlink()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Series Finished Early'),
                'message': _('Current task marked as Done and %d future pending task(s) removed.') % count,
                'type': 'success',
                'sticky': False,
            }
        }

    def action_cancel_future_series(self):
        """Cancels/deletes all remaining pending future tasks in this recurring series."""
        self.ensure_one()
        current_user = self.env.user
        is_admin = current_user.has_group('base.group_system') or current_user.has_group('base.group_erp_manager') or current_user.id in (1, 2)
        if not is_admin and not self.can_edit_manager_fields:
            raise UserError(_("Only the task assigner, senior manager, or admin can cancel future recurring tasks."))

        # Find all future pending tasks matching this series
        if self.recurring_group_id:
            domain = [
                ('recurring_group_id', '=', self.recurring_group_id),
                ('state', '=', 'pending'),
                ('id', '!=', self.id),
            ]
        else:
            domain = [
                ('assigned_to_id', '=', self.assigned_to_id.id),
                ('name', '=', self.name),
                ('state', '=', 'pending'),
                ('id', '!=', self.id),
            ]
        if self.date_deadline:
            domain.append(('date_deadline', '>=', self.date_deadline))

        future_tasks = self.sudo().search(domain)
        count = len(future_tasks)
        if future_tasks:
            future_tasks.unlink()

        # Stop recurrence on current task as well
        self.write({'is_recurring': False})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Recurring Series Stopped'),
                'message': _('Successfully removed %d remaining future task(s) from the calendar.') % count,
                'type': 'success',
                'sticky': False,
            }
        }

    def action_open_related_record(self):
        """1-Click Smart Button to directly open the linked Lead, Quote, Equipment, Customer, etc."""
        self.ensure_one()
        model = self.related_model
        res_id = self.related_res_id
        if not model or not res_id:
            raise UserError(_("No related record is linked to this task."))

        view_type = 'form'
        action_name = self.related_record_display or "Linked Record"
        return {
            'type': 'ir.actions.act_window',
            'name': action_name,
            'res_model': model,
            'res_id': res_id,
            'views': [(False, view_type)],
            'target': 'current',
        }

    def unlink(self):
        """Clean up associated notification messages and activities so deleted tasks do not linger in notification bell."""
        task_ids = self.ids
        if task_ids:
            # Delete related notification messages
            self.env['mail.message'].sudo().search([
                ('model', '=', 'crm.task.management'),
                ('res_id', 'in', task_ids),
            ]).unlink()
            # Delete related activities
            self.env['mail.activity'].sudo().search([
                ('res_model', '=', 'crm.task.management'),
                ('res_id', 'in', task_ids),
            ]).unlink()
        return super(CrmTaskManagement, self).unlink()

    def action_open_full_detail_form(self):
        """Opens the full detailed task form view from the calendar quick popup."""
        self.ensure_one()
        form_view_id = self.env.ref('custom_crm_extended.view_crm_task_management_form', raise_if_not_found=False)
        return {
            'type': 'ir.actions.act_window',
            'name': self.name or 'Task Details',
            'res_model': 'crm.task.management',
            'res_id': self.id,
            'views': [(form_view_id.id if form_view_id else False, 'form')],
            'target': 'current',
        }

    def action_preview_task_attachment(self):
        return True

    @api.model
    def action_get_task_attachment_preview(self, res_id=None, raw_b64=None, filename=None, field_name='attachment_file'):
        if res_id:
            rec = self.sudo().browse(int(res_id))
            if rec.exists():
                raw_b64 = rec.attachment_file or raw_b64
                filename = rec.attachment_name or filename

        return self.env['equipment.master'].action_get_invoice_preview_content(
            res_id=False, raw_b64=raw_b64, filename=filename
        )


class CrmTaskAttachment(models.Model):
    _name = 'crm.task.attachment'
    _description = 'Task Attachment'

    task_id = fields.Many2one('crm.task.management', string='Task', ondelete='cascade')
    name = fields.Char(string='File Name')
    file = fields.Binary(string='File', attachment=True)

    def action_preview_file(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/crm.task.attachment/{self.id}/file/{self.name}?download=false',
            'target': 'new',
        }

    def action_download_file(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/crm.task.attachment/{self.id}/file/{self.name}?download=true',
            'target': 'self',
        }


# ── Rich Display Name Customizations for Task Management Selection Dropdowns ──
class CrmLeadRichName(models.Model):
    _inherit = 'crm.lead'

    @api.depends('name', 'partner_id.name')
    @api.depends_context('task_mgmt_rich_display')
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get('task_mgmt_rich_display'):
            for rec in self:
                partner_name = rec.partner_id.name if rec.partner_id else ""
                rec.display_name = f"{rec.name} - {partner_name}" if partner_name else (rec.name or "")

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        if self.env.context.get('task_mgmt_rich_display') and name:
            domain = list(domain or []) + ['|', ('name', operator, name), ('partner_id.name', operator, name)]
            name = ''
        return super()._name_search(name=name, domain=domain, operator=operator, limit=limit, order=order)


class SaleOrderRichName(models.Model):
    _inherit = 'sale.order'

    @api.depends('name', 'partner_id.name')
    @api.depends_context('task_mgmt_rich_display')
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get('task_mgmt_rich_display'):
            for rec in self:
                partner_name = rec.partner_id.name if rec.partner_id else ""
                rec.display_name = f"{rec.name} - {partner_name}" if partner_name else (rec.name or "")

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        if self.env.context.get('task_mgmt_rich_display') and name:
            domain = list(domain or []) + ['|', ('name', operator, name), ('partner_id.name', operator, name)]
            name = ''
        return super()._name_search(name=name, domain=domain, operator=operator, limit=limit, order=order)


class EquipmentMasterRichName(models.Model):
    _inherit = 'equipment.master'

    @api.depends('equipment_id', 'name.name', 'partner_id.name')
    @api.depends_context('task_mgmt_rich_display')
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get('task_mgmt_rich_display'):
            for rec in self:
                eq_no = rec.equipment_id or (rec.name.name if rec.name else "") or f"EQ #{rec.id}"
                partner_name = rec.partner_id.name if rec.partner_id else ""
                rec.display_name = f"{eq_no} - {partner_name}" if partner_name else eq_no

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        if self.env.context.get('task_mgmt_rich_display') and name:
            domain = list(domain or []) + ['|', ('equipment_id', operator, name), ('partner_id.name', operator, name)]
            name = ''
        return super()._name_search(name=name, domain=domain, operator=operator, limit=limit, order=order)


class ServiceTicketRichName(models.Model):
    _inherit = 'service.ticket'

    @api.depends('ticket_id', 'name', 'partner_id.name')
    @api.depends_context('task_mgmt_rich_display')
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get('task_mgmt_rich_display'):
            for rec in self:
                tck_no = rec.ticket_id or rec.name or f"Ticket #{rec.id}"
                partner_name = rec.partner_id.name if rec.partner_id else ""
                rec.display_name = f"{tck_no} - {partner_name}" if partner_name else tck_no

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        if self.env.context.get('task_mgmt_rich_display') and name:
            domain = list(domain or []) + ['|', ('ticket_id', operator, name), ('partner_id.name', operator, name)]
            name = ''
        return super()._name_search(name=name, domain=domain, operator=operator, limit=limit, order=order)


class AmcContractRichName(models.Model):
    _inherit = 'amc.contract'

    @api.depends('name', 'partner_id.name')
    @api.depends_context('task_mgmt_rich_display')
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get('task_mgmt_rich_display'):
            for rec in self:
                amc_no = rec.name or f"AMC #{rec.id}"
                partner_name = rec.partner_id.name if rec.partner_id else ""
                rec.display_name = f"{amc_no} - {partner_name}" if partner_name else amc_no

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        if self.env.context.get('task_mgmt_rich_display') and name:
            domain = list(domain or []) + ['|', ('name', operator, name), ('partner_id.name', operator, name)]
            name = ''
        return super()._name_search(name=name, domain=domain, operator=operator, limit=limit, order=order)


class MailActivityScheduleOverride(models.TransientModel):
    _inherit = 'mail.activity.schedule'

    @api.model
    def default_get(self, fields_list):
        return super().default_get(fields_list)


class MailActivityRedirect(models.Model):
    _inherit = 'mail.activity'

    @api.model
    def action_feedback_schedule_next(self):
        return super().action_feedback_schedule_next()


class MailThreadActivityAction(models.AbstractModel):
    _inherit = 'mail.thread'

    def action_schedule_activity(self):
        """Redirect Schedule Activity on the 6 entities to Assign Work Wizard with prefilled context."""
        self.ensure_one()
        valid_models = {
            'crm.lead': 'lead_id',
            'sale.order': 'order_id',
            'res.partner': 'partner_id',
            'equipment.master': 'equipment_id',
            'service.ticket': 'ticket_id',
            'amc.contract': 'amc_id',
        }
        if self._name in valid_models:
            wizard_action = self.env.ref('custom_crm_extended.action_crm_task_assign_wizard', raise_if_not_found=False)
            if wizard_action:
                action = wizard_action.read()[0]
                action['context'] = {
                    'default_related_model': self._name,
                    'default_res_id': self.id,
                    'active_model': self._name,
                    'active_id': self.id,
                    f"default_{valid_models[self._name]}": self.id,
                }
                return action
        return super().action_schedule_activity() if hasattr(super(), 'action_schedule_activity') else False




