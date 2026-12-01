from odoo import http, fields
from datetime import timedelta
from odoo.http import request, root
from odoo.addons.web.controllers.home import Home

SESSION_1_YEAR = 365 * 24 * 60 * 60

if hasattr(http, 'SESSION_LIFETIME'):
    http.SESSION_LIFETIME = SESSION_1_YEAR

if hasattr(root, 'session_store') and root.session_store:
    root.session_store.session_timeout = SESSION_1_YEAR

class CrmWhitelabelController(http.Controller):
    @http.route(['/favicon.ico'], type='http', auth='public', website=True, sitemap=False, readonly=True)
    def favicon(self, **kw):
        return request.redirect('/web/static/img/favicon.ico', code=301)
 
    @http.route('/crm/dashboard-preview', type='http', auth='public', website=False)
    def dashboard_preview(self, **kw):
        return request.render('crm_whitelabel.dashboard_preview_template', {})

    @http.route('/crm/analytics', type='http', auth='user', website=False)
    def crm_analytics(self, **kw):
        action = request.env.ref('crm_whitelabel.action_crm_analytics_dashboard', raise_if_not_found=False)
        action_id = action.id if action else ''
        return request.redirect(f'/web#action={action_id}')

    @http.route('/crm/user/get_profile', type='jsonrpc', auth='user')
    def get_user_profile(self, user_id=None, **kw):
        try:
            target_uid = int(user_id) if user_id else (int(kw.get('user_id')) if kw.get('user_id') else request.env.user.id)
            user = request.env['res.users'].sudo().browse(target_uid)
            if not user.exists():
                user = request.env.user.sudo()

            partner = user.partner_id.sudo() if user.partner_id else False
            
            # Find linked employee directly by user_id or employee_id
            emp = request.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
            if not emp and getattr(user, 'employee_id', None) and user.employee_id:
                emp = user.employee_id.sudo()

            img_str = False
            if user.image_128:
                try:
                    img_val = user.image_128
                    if isinstance(img_val, bytes):
                        img_str = img_val.decode('ascii')
                    elif isinstance(img_val, str):
                        img_str = img_val
                except Exception:
                    img_str = False

            email_val = (partner and partner.email) or user.email or (emp and emp.work_email) or ''
            phone_val = (partner and partner.phone) or getattr(user, 'phone', None) or (emp and emp.work_phone) or ''
            mobile_val = (partner and partner.mobile) or getattr(user, 'mobile', None) or (emp and emp.mobile_phone) or ''

            # 1. Job Position / Role
            job_title = ''
            if getattr(user, 'crm_job_id', None) and user.crm_job_id:
                job_title = user.crm_job_id.name or ''
            elif emp and getattr(emp, 'job_id', None) and emp.job_id:
                job_title = emp.job_id.name or ''
            elif emp and getattr(emp, 'job_title', None) and emp.job_title:
                job_title = emp.job_title or ''

            # 2. Department
            department = ''
            if getattr(user, 'crm_department_id', None) and user.crm_department_id:
                department = user.crm_department_id.name or ''
            elif emp and getattr(emp, 'department_id', None) and emp.department_id:
                department = emp.department_id.name or ''

            # 3. Reports To (Manager)
            manager = ''
            if getattr(user, 'crm_manager_id', None) and user.crm_manager_id:
                manager = user.crm_manager_id.name or ''
            elif emp and getattr(emp, 'parent_id', None) and emp.parent_id:
                manager = emp.parent_id.name or ''

            # 4. Expense / Voucher Approver
            expense_manager = ''
            try:
                approver = request.env['service.ticket'].sudo()._get_voucher_approver_for_employee(user)
                if approver:
                    expense_manager = approver.name or ''
            except Exception:
                pass
            if not expense_manager and getattr(user, 'crm_expense_manager_id', None) and user.crm_expense_manager_id:
                expense_manager = user.crm_expense_manager_id.name or ''

            return {
                'id': user.id,
                'name': user.name or (partner and partner.name) or (emp and emp.name) or '',
                'login': user.login or '',
                'email': email_val,
                'phone': phone_val,
                'mobile': mobile_val,
                'image_128': img_str,
                'job_title': job_title,
                'department': department,
                'manager': manager,
                'expense_manager': expense_manager,
            }
        except Exception as e:
            import logging
            _logger = logging.getLogger(__name__)
            _logger.exception("CRM profile load error: %s", e)
            u = request.env.user.sudo()
            return {
                'id': u.id,
                'name': u.name or '',
                'login': u.login or '',
                'email': u.email or (u.partner_id and u.partner_id.email) or '',
                'phone': getattr(u, 'phone', None) or (u.partner_id and u.partner_id.phone) or '',
                'mobile': getattr(u, 'mobile', None) or (u.partner_id and u.partner_id.mobile) or '',
                'image_128': False,
                'job_title': (getattr(u, 'crm_job_id', None) and u.crm_job_id.name) or '',
                'department': (getattr(u, 'crm_department_id', None) and u.crm_department_id.name) or '',
                'manager': (getattr(u, 'crm_manager_id', None) and u.crm_manager_id.name) or '',
                'expense_manager': (request.env['service.ticket'].sudo()._get_voucher_approver_for_employee(u).name if request.env['service.ticket'].sudo()._get_voucher_approver_for_employee(u) else (getattr(u, 'crm_expense_manager_id', None) and u.crm_expense_manager_id.name)) or '',
            }

    @http.route('/crm/user/save_profile', type='jsonrpc', auth='user')
    def save_user_profile(self, name=None, login=None, email=None, phone=None, mobile=None, **kw):
        try:
            user = request.env.user.sudo()
            partner = user.partner_id.sudo() if user.partner_id else False
            user_vals = {}
            partner_vals = {}

            if login:
                cleaned_login = login.strip()
                if cleaned_login != user.login:
                    existing = request.env['res.users'].sudo().search([
                        ('login', '=ilike', cleaned_login),
                        ('id', '!=', user.id)
                    ], limit=1)
                    if existing:
                        return {'success': False, 'error': f"Login ID '{cleaned_login}' is already in use by another user."}
                    user_vals['login'] = cleaned_login

            if name:
                clean_name = name.strip()
                user_vals['name'] = clean_name
                if partner:
                    partner_vals['name'] = clean_name

            if email is not None:
                clean_email = email.strip()
                user_vals['email'] = clean_email
                if partner:
                    partner_vals['email'] = clean_email

            if phone is not None:
                clean_phone = phone.strip()
                if hasattr(user, 'phone'):
                    user_vals['phone'] = clean_phone
                if partner:
                    partner_vals['phone'] = clean_phone

            if mobile is not None:
                clean_mobile = mobile.strip()
                if hasattr(user, 'mobile'):
                    user_vals['mobile'] = clean_mobile
                if partner:
                    partner_vals['mobile'] = clean_mobile

            if user_vals:
                user.write(user_vals)
            if partner_vals and partner:
                partner.write(partner_vals)

            # Sync linked employee
            emp = request.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
            if emp:
                emp_vals = {}
                if name:
                    emp_vals['name'] = clean_name
                if email is not None:
                    emp_vals['work_email'] = clean_email
                if phone is not None:
                    emp_vals['work_phone'] = clean_phone
                if mobile is not None:
                    emp_vals['mobile_phone'] = clean_mobile
                if emp_vals:
                    emp.write(emp_vals)

            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': str(e)}

class PersistentHome(Home):
    @http.route('/', type='http', auth="none")
    def index(self, s_action=None, **kw):
        if request.session.uid:
            return request.redirect('/app/action-435')
        return super(PersistentHome, self).index(s_action=s_action, **kw)

    @http.route('/web/login', type='http', auth="public", sitemap=False)
    def web_login(self, redirect=None, **kw):
        if request.session.uid and not redirect and not kw.get('message') and not request.params.get('message'):
            return request.redirect('/app/action-435')
        
        response = super(PersistentHome, self).web_login(redirect=redirect, **kw)
        
        if request and request.session and request.session.uid:
            try:
                request.future_response.set_cookie('session_id', request.session.sid, max_age=SESSION_1_YEAR, httponly=True)
            except Exception:
                pass
                
        return response

try:
    from odoo.addons.auth_signup.controllers.main import AuthSignupHome

    class CustomAuthSignupHome(AuthSignupHome):
        def _validate_link_state(self, qcontext, template_xml_id, is_reset=False):
            """Enforce rejection and configured expiration limit before allowing signup/reset form or submission."""
            if not qcontext.get('token'):
                return None
            login_val = (qcontext.get('login') or qcontext.get('user_real_login') or '').strip()
            if not login_val:
                return None
            target_user = request.env['res.users'].sudo().search([('login', '=', login_val)], limit=1)
            if not target_user:
                return None

            now = fields.Datetime.now()
            if not is_reset:
                if getattr(target_user, 'invitation_state', False) == 'rejected':
                    qcontext.pop('token', None)
                    qcontext['error'] = "This invitation has been rejected by the administrator and is no longer valid."
                    return request.render(template_xml_id, qcontext)
                exp_at = getattr(target_user, 'invitation_expires_at', False)
                if exp_at and now > exp_at:
                    qcontext.pop('token', None)
                    qcontext['error'] = "This activation link has expired. Please contact your administrator to send a new invitation."
                    return request.render(template_xml_id, qcontext)
            else:
                exp_at = getattr(target_user, 'reset_expires_at', False)
                if exp_at and now > exp_at:
                    qcontext.pop('token', None)
                    qcontext['error'] = "This password reset link has expired. Please request a new reset link."
                    return request.render(template_xml_id, qcontext)
            return None

        @http.route('/web/reset_password', type='http', auth='public', website=True, sitemap=False)
        def web_auth_reset_password(self, *args, **kw):
            # If the user is currently logged into an account in this browser,
            # Odoo security blocks them from accessing another user's reset token (403 Access Denied).
            # Redirect through /web/session/logout to cleanly wipe the session cookie before loading the reset form.
            token = kw.get('token') or request.params.get('token')
            if request.session.uid and token:
                db = kw.get('db') or request.params.get('db') or ''
                from urllib.parse import quote_plus
                target = f"/web/reset_password?token={token}"
                if db:
                    target += f"&db={db}"
                return request.redirect(f"/web/session/logout?redirect={quote_plus(target)}")

            try:
                qcontext = self.get_auth_signup_qcontext()

                # CASE 1: Link opened or password submitted with token - verify configured expiration first
                if qcontext.get('token'):
                    blocked = self._validate_link_state(qcontext, 'auth_signup.reset_password', is_reset=True)
                    if blocked:
                        return blocked

                # CASE 1B: Setting New Password (User clicked link from email, token is present)
                if request.httprequest.method == 'POST' and qcontext.get('token'):
                    login_val = (qcontext.get('login') or qcontext.get('user_real_login') or '').strip()
                    self.do_signup(qcontext)
                    if login_val:
                        u_done = request.env['res.users'].sudo().search([('login', '=', login_val)], limit=1)
                        if u_done and 'reset_expires_at' in u_done._fields:
                            u_done.sudo().write({'reset_expires_at': False})
                    from urllib.parse import quote_plus
                    msg = quote_plus("Password reset successfully! Please log in with your new password.")
                    return request.redirect(f"/web/session/logout?redirect=/web/login%3Fmessage%3D{msg}")

                # CASE 2: Requesting Reset Email (Initial forgot password request, no token)
                if request.httprequest.method == 'POST' and not qcontext.get('token'):
                    login_val = (kw.get('login') or qcontext.get('login') or '').strip()
                    # Search by unique username (login) first, then fallback to email
                    user = request.env['res.users'].sudo().search([('login', '=', login_val)], limit=1)
                    if not user:
                        user = request.env['res.users'].sudo().search([('email', '=', login_val)], limit=1)
                    
                    if not user:
                        qcontext['error'] = "No user found with this username."
                        return request.render('auth_signup.reset_password', qcontext)
                    
                    user_email = user.email or (user.partner_id and user.partner_id.email)
                    if not user_email or not user_email.strip():
                        qcontext['error'] = "No email address is linked to this account. Please contact your administrator to add your email."
                        return request.render('auth_signup.reset_password', qcontext)
                    
                    # Check if dynamic Template 2 is configured
                    tmpl = request.env['auth.email.template'].sudo().search([('template_key', '=', 'reset_password')], limit=1)
                    hours = 24
                    if tmpl and tmpl.link_expiry_value:
                        val = tmpl.link_expiry_value
                        unit = tmpl.link_expiry_unit or 'hours'
                        hours = val * 24 if unit == 'days' else val
                        request.env['ir.config_parameter'].sudo().set_param('auth_signup.reset_password.validity.hours', str(hours))
                    if 'reset_expires_at' in user._fields:
                        user.sudo().write({'reset_expires_at': fields.Datetime.now() + timedelta(hours=hours)})

                    # Prepare partner signup token specifically for password reset
                    user.partner_id.signup_prepare(signup_type="reset")
                    signup_urls = user.partner_id._get_signup_url_for_action()
                    raw_url = signup_urls.get(user.partner_id.id, f"/web/reset_password?login={user.login}")

                    # Ensure the reset URL includes the exact host and port (e.g. :8070)
                    base_url = request.httprequest.host_url.rstrip('/')
                    if raw_url.startswith('http://') or raw_url.startswith('https://'):
                        reset_url = raw_url
                    else:
                        reset_url = f"{base_url}{raw_url}"

                    # Test environment specific: If accessing via test IP, ensure port 8070 is attached
                    if '34.14.132.247' in reset_url and ':8070' not in reset_url:
                        reset_url = reset_url.replace('34.14.132.247', '34.14.132.247:8070')

                    mail_server = request.env['ir.mail_server'].sudo().search([('active', '=', True)], limit=1)
                    try:
                        if tmpl:
                            tmpl.send_templated_email(
                                user=user,
                                recipient_email=user_email,
                                action_url=reset_url,
                                mail_server=mail_server,
                                raise_exception=True,
                            )
                        else:
                            company = user.company_id or request.env.company
                            comp_name = company.name if company else "CRM"
                            user_smtp = mail_server.smtp_user if mail_server and mail_server.smtp_user else 'crm@yantradynamics.in'
                            mail_values = {
                                'subject': f"Password Reset Instructions - {comp_name}",
                                'body_html': f"""
                                <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 30px; border: 1px solid #E2E8F0; border-radius: 12px; background: #FFFFFF;">
                                    <h2 style="color: #1a3d6e; margin: 0 0 15px 0;">{comp_name}</h2>
                                    <p style="color: #1E293B; font-size: 14px;">Hello <strong>{user.name}</strong>,</p>
                                    <p style="color: #475569; font-size: 14px;">A password reset was requested for your CRM account. Click the button below:</p>
                                    <div style="text-align: center; margin: 30px 0;">
                                        <a href="{reset_url}" style="background: #1a3d6e; color: #FFFFFF; text-decoration: none; padding: 12px 30px; border-radius: 6px; font-weight: bold; font-size: 14px; display: inline-block;">Reset Password</a>
                                    </div>
                                    <p style="color: #64748B; font-size: 12px;">If you did not request a password reset, you can safely ignore this email.</p>
                                </div>
                                """,
                                'email_to': user_email,
                                'email_from': f"{comp_name} <{user_smtp}>",
                                'auto_delete': True,
                            }
                            if mail_server:
                                mail_values['mail_server_id'] = mail_server.id
                            mail = request.env['mail.mail'].sudo().create(mail_values)
                            mail.send(raise_exception=True)
                        qcontext['message'] = f"A password reset link has been sent to {user_email}. Please check your inbox or spam folder."
                        return request.render('auth_signup.reset_password', qcontext)
                    except Exception as mail_err:
                        import logging
                        _logger = logging.getLogger(__name__)
                        _logger.exception("Mail delivery error: %s", mail_err)
                        qcontext['error'] = f"Failed to send email: {str(mail_err)}"
                        return request.render('auth_signup.reset_password', qcontext)

                return super(CustomAuthSignupHome, self).web_auth_reset_password(*args, **kw)
            except Exception as e:
                import logging
                _logger = logging.getLogger(__name__)
                _logger.exception("Error in web_auth_reset_password: %s", e)
                try:
                    qcontext = self.get_auth_signup_qcontext()
                except Exception:
                    qcontext = {}
                qcontext['error'] = str(e)
                return request.render('auth_signup.reset_password', qcontext)

        @http.route('/web/signup', type='http', auth='public', website=True, sitemap=False)
        def web_auth_signup(self, *args, **kw):
            token = kw.get('token') or request.params.get('token')
            if request.session.uid and token:
                db = kw.get('db') or request.params.get('db') or ''
                from urllib.parse import quote_plus
                target = f"/web/signup?token={token}"
                if db:
                    target += f"&db={db}"
                return request.redirect(f"/web/session/logout?redirect={quote_plus(target)}")

            qcontext = self.get_auth_signup_qcontext()

            if qcontext.get('token'):
                blocked = self._validate_link_state(qcontext, 'auth_signup.signup', is_reset=False)
                if blocked:
                    return blocked

            if request.httprequest.method == 'POST' and qcontext.get('token'):
                # Ensure the login value stays fixed to the user's username
                if qcontext.get('user_real_login'):
                    qcontext['login'] = qcontext['user_real_login']
                login_val = (qcontext.get('login') or '').strip()

                try:
                    self.do_signup(qcontext)
                    # Automatically mark user as confirmed (lookup by login since Odoo 19 does not store signup_token on res.partner)
                    target_user = False
                    if login_val:
                        target_user = request.env['res.users'].sudo().search([('login', '=', login_val)], limit=1)
                    if not target_user and request.env.user and not request.env.user._is_public():
                        target_user = request.env.user.sudo()
                    if target_user:
                        vals_done = {'invitation_state': 'confirmed'}
                        if 'invitation_expires_at' in target_user._fields:
                            vals_done['invitation_expires_at'] = False
                        target_user.write(vals_done)

                        # Officially create the linked hr.employee profile NOW upon invitation acceptance & password setup
                        try:
                            target_user.action_create_employee_for_user()
                        except Exception as emp_err:
                            import logging
                            logging.getLogger(__name__).warning("Failed to create employee for confirmed user %s: %s", target_user.id, emp_err)

                        # Send Template 3 (Password Changed / Account Confirmed) if enabled
                        tmpl3 = request.env['auth.email.template'].sudo().search([('template_key', '=', 'password_changed')], limit=1)
                        if tmpl3 and tmpl3.send_confirmation and target_user.email:
                            try:
                                login_url = tmpl3._normalize_action_url('/web/login')
                                mail_server = request.env['ir.mail_server'].sudo().search([('active', '=', True)], limit=1)
                                tmpl3.send_templated_email(
                                    user=target_user,
                                    recipient_email=target_user.email,
                                    action_url=login_url,
                                    mail_server=mail_server,
                                    raise_exception=False,
                                )
                            except Exception as err:
                                import logging
                                logging.getLogger(__name__).warning("Failed to send password changed confirmation: %s", err)
                    from urllib.parse import quote_plus
                    msg = quote_plus("Password reset successfully! Please log in with your new password.")
                    return request.redirect(f"/web/session/logout?redirect=/web/login%3Fmessage%3D{msg}")
                except Exception as e:
                    import logging
                    _logger = logging.getLogger(__name__)
                    _logger.exception("Error in reset password do_signup: %s", e)
                    qcontext['error'] = str(e)
                    return request.render('auth_signup.signup', qcontext)

            return super(CustomAuthSignupHome, self).web_auth_signup(*args, **kw)
except Exception:
    pass
