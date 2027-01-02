/** @odoo-module **/
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { RelationalModel } from "@web/model/relational_model/relational_model";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { FormController } from "@web/views/form/form_controller";
import { ListController } from "@web/views/list/list_controller";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { useService } from "@web/core/utils/hooks";
import { useState, onWillStart, onMounted, onWillUnmount } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { notificationService } from "@web/core/notifications/notification_service";
import { user } from "@web/core/user";
import { Dropdown } from "@web/core/dropdown/dropdown";

// Global error handler: Catch FetchRecordError / Missing Record errors and prevent Owl lifecycle crashes
registry.category("error_handlers").add("missing_record_error_handler", ({ error, env }) => {
    const errorStr = (error?.message || error?.cause?.message || error?.toString() || "").toLowerCase();
    const isMissing = errorStr.includes("cannot be found") ||
        errorStr.includes("might have been deleted") ||
        errorStr.includes("missingerror") ||
        error?.name === "FetchRecordError" ||
        error?.cause?.name === "FetchRecordError";
    if (isMissing) {
        try {
            if (env?.services?.notification) {
                env.services.notification.add(_t("The requested record is not available or has been deleted."), {
                    type: "warning",
                    sticky: false,
                });
            }
            if (window.navigateBackFromForm) {
                window.navigateBackFromForm(window.__crm_current_form_model, env?.services?.action);
            }
        } catch (e) { }
        return true; // Mark as handled to prevent OwlError crash dialog
    }
});

// Suppress unhandled FetchRecordError inside RelationalModel
patch(RelationalModel.prototype, {
    async load(params) {
        try {
            return await super.load(...arguments);
        } catch (error) {
            const msg = (error?.message || error?.cause?.message || "").toLowerCase();
            if (error?.name === "FetchRecordError" || error?.cause?.name === "FetchRecordError" || msg.includes("cannot be found") || msg.includes("deleted")) {
                console.warn("RelationalModel.load: record missing/deleted, suppressing Owl crash:", error);
                if (window.navigateBackFromForm) {
                    window.navigateBackFromForm(params?.resModel || window.__crm_current_form_model);
                }
                return;
            }
            throw error;
        }
    },
});

document.addEventListener("dragover", (ev) => {
    const zone = ev.target.closest(".crm_po_dropzone");
    if (!zone) return;
    ev.preventDefault();
    zone.classList.add("crm_drag_over");
});

document.addEventListener("dragleave", (ev) => {
    const zone = ev.target.closest(".crm_po_dropzone");
    if (!zone || zone.contains(ev.relatedTarget)) return;
    zone.classList.remove("crm_drag_over");
});

document.addEventListener("drop", (ev) => {
    const zone = ev.target.closest(".crm_po_dropzone");
    if (!zone) return;
    ev.preventDefault();
    zone.classList.remove("crm_drag_over");
    const fileInput = zone.querySelector('input[type="file"]');
    if (fileInput && ev.dataTransfer && ev.dataTransfer.files.length) {
        fileInput.files = ev.dataTransfer.files;
        fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    }
});

// Centralized Interceptor: Convert Missing Record error notifications into clean Modal Popup
patch(notificationService, {
    start(env) {
        const originalNotification = super.start(...arguments);
        return {
            ...originalNotification,
            add(message, options = {}) {
                const msgStr = (typeof message === "string" ? message : (message?.toString() || "")).toLowerCase();

                // Detect Missing Record error across ALL models
                if (msgStr.includes("cannot be found") ||
                    msgStr.includes("might have been deleted") ||
                    msgStr.includes("missingerror") ||
                    msgStr.includes("does not exist")) {

                    // Remove blank container and render Design 2: Enterprise Minimalist
                    setTimeout(() => {
                        const targetContainer = document.querySelector(".o_action_manager") || document.body;
                        if (targetContainer) {
                            targetContainer.innerHTML = `
                                <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100vh; min-height:100vh; width:100%; text-align:center; padding:0 clamp(1.5rem, 3vw, 2.5rem); font-family:inherit; background-color:#ffffff; background-image:radial-gradient(circle at 50% 50%, rgba(224, 242, 254, 0.6) 0%, rgba(240, 249, 255, 0.2) 20vh, transparent 50vh), radial-gradient(circle at 50% 50%, #475569 clamp(0.05rem, 0.08vw, 0.07rem), transparent clamp(0.05rem, 0.08vw, 0.07rem)); background-size:100% 100%, clamp(1.1rem, 1.8vw, 1.4rem) clamp(1.1rem, 1.8vw, 1.4rem); -webkit-mask-image:radial-gradient(circle at 50% 50%, rgba(0,0,0,1) 0%, rgba(0,0,0,0.85) 38vh, transparent 50vh); mask-image:radial-gradient(circle at 50% 50%, rgba(0,0,0,1) 0%, rgba(0,0,0,0.85) 38vh, transparent 50vh); box-sizing:border-box;">
                                    <div style="font-size:clamp(2.2rem, 5.5vw, 3.8rem); font-weight:900; line-height:1; letter-spacing:0.04em; background:linear-gradient(135deg, #0284c7 0%, #38bdf8 60%, #0369a1 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; margin-bottom:clamp(1.2rem, 2.5vh, 1.8rem); user-select:none; text-transform:uppercase;">
                                        404 NOT FOUND
                                    </div>
                                    <h1 style="font-size:clamp(1.5rem, 3vw, 2.2rem); font-weight:800; color:#0f172a; margin:0 0 clamp(0.9rem, 2vh, 1.3rem) 0; letter-spacing:-0.03em; line-height:1.2;">
                                        Oops! Record Not Found
                                    </h1>
                                    <p style="color:#334155; font-size:clamp(0.95rem, 1.4vw, 1.05rem); font-weight:500; max-width:480px; margin:0 0 clamp(1.8rem, 3.5vh, 2.5rem) 0; line-height:1.7;">
                                        We couldn't find the record you requested. It might have been deleted or the link is incorrect.
                                    </p>
                                    <div style="display:flex; gap:clamp(0.75rem, 1.5vw, 1.25rem); align-items:center; justify-content:center; flex-wrap:wrap;">
                                        <button id="btn_crm_goback" style="background:#ffffff; color:#334155; border:2px solid #cbd5e1; padding:clamp(0.6rem, 1.2vh, 0.75rem) clamp(1.2rem, 2vw, 1.6rem); font-size:clamp(0.85rem, 1.2vw, 0.95rem); font-weight:600; border-radius:8px; cursor:pointer; transition:all 0.2s; box-shadow:0 1px 2px rgba(0,0,0,0.05);">
                                            Go Back
                                        </button>
                                        <button id="btn_crm_dashboard" style="background:#0284c7; color:#ffffff; border:none; padding:clamp(0.6rem, 1.2vh, 0.75rem) clamp(1.4rem, 2.2vw, 1.8rem); font-size:clamp(0.85rem, 1.2vw, 0.95rem); font-weight:600; border-radius:8px; cursor:pointer; box-shadow:0 2px 8px rgba(2,132,199,0.3); transition:all 0.2s;">
                                            Dashboard
                                        </button>
                                    </div>
                                </div>
                            `;

                            // Bind Button Actions
                            document.getElementById("btn_crm_goback")?.addEventListener("click", () => {
                                if (window.history.length > 1) {
                                    window.history.back();
                                } else {
                                    window.location.replace("/app/action-435");
                                }
                            });

                            document.getElementById("btn_crm_dashboard")?.addEventListener("click", () => {
                                window.location.replace("/app/action-435");
                            });
                        }
                    }, 50);

                    return () => { }; // Suppress ugly red toast
                }

                return originalNotification.add(message, options);
            }
        };
    }
});

patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.action = useService("action");
        this.orm = useService("orm");
        window.__crm_action_service = this.action;
        window.__crm_control_panel = this;
        this.empFilterState = useState({ accessibleEmployees: [] });

        onWillStart(async () => {
            try {
                const emps = await rpc("/web/dataset/call_kw", {
                    model: "res.users",
                    method: "get_accessible_employees",
                    args: [],
                    kwargs: {},
                });
                if (Array.isArray(emps)) {
                    this.empFilterState.accessibleEmployees = emps;
                }
            } catch (e) {
                this.empFilterState.accessibleEmployees = [];
            }
        });
    },
    goDashboard() {
        this.action.doAction(435);
    },
    openAssignWorkWizard() {
        this.action.doAction("custom_crm_extended.action_crm_task_assign_wizard", {
            onClose: async () => {
                const currentController = this.action.currentController;
                if (currentController?.model?.load) {
                    await currentController.model.load();
                } else if (currentController?.model?.root?.load) {
                    await currentController.model.root.load();
                }
            },
        });
    },
    async createNewLead() {
        const wizardId = await this.orm.create("crm.lead.wizard", [{ step: 1 }]);
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "crm.lead.wizard",
            res_id: wizardId[0],
            views: [[false, "form"]],
            target: "new",
            name: "Lead Creation",
        });
    },

    get canShowTaskCalendarNewButton() {
        const resModel = this.env.searchModel?.resModel || this.action?.currentController?.props?.resModel;
        const viewType = this.env.config?.viewType || this.action?.currentController?.props?.type;
        return resModel === "crm.task.management" && viewType === "calendar";
    },

    get canShowDashboardButton() {
        // Do NOT show Dashboard button inside modal popup dialogs!
        const ctx = this.env.searchModel?.context || {};
        if (ctx.is_unscheduled_modal || this.env.config?.target === "new") {
            return false;
        }
        return true;
    },

    get canShowVoucherConfigButton() {
        // Strictly restricted to System Administrator only - never show to dept managers, managers, global managers, or employees
        const viewAsUid = sessionStorage.getItem("crm_view_as_uid") || sessionStorage.getItem("crm_view_as_user_id");
        const isAdmin = !viewAsUid && (Boolean(user.isAdmin) || user.userId === 1);
        if (!isAdmin) {
            return false;
        }
        const resModel = this.env.searchModel?.resModel || this.action?.currentController?.props?.resModel;
        const viewType = this.env.config?.viewType || this.action?.currentController?.props?.type;
        const isVoucherModel = resModel === "service.ticket.voucher.batch" || resModel === "service.ticket.voucher.line";
        return isVoucherModel && viewType === "list";
    },

    openVoucherConfiguration() {
        this.action.doAction("custom_crm_extended.action_expense_setting");
    },

    get unscheduledTasksCount() {
        return window.__crm_unscheduled_count || 0;
    },

    async toggleUnscheduledTasksModal() {
        // Open Unscheduled tasks in standard view target with full Action menus, Delete, Export and Search
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "Unscheduled Tasks",
            res_model: "crm.task.management",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            view_mode: "list,form",
            domain: [["date_deadline", "=", false], ["state", "=", "pending"]],
            context: {
                search_default_pending: 1,
                default_state: "pending",
            },
            target: "current",
        });
    },

    get isTotalPipelineView() {
        const ctx = this.env.searchModel?.context || {};
        const viewType = this.env.config?.viewType;
        return ctx.from_total_pipeline === true && viewType === "list";
    },

    get currentStageFilter() {
        const ctx = this.env.searchModel?.context || {};
        return ctx.default_stage_filter_val || "all";
    },

    onStageFilterChange(ev) {
        const val = ev.target.value;
        const ctx = this.env.searchModel?.context || {};
        const selectedText = ev.target.options[ev.target.selectedIndex].text;
        const currentEmp = ctx.filter_employee_user_id || "all";
        try {
            sessionStorage.setItem("crm_from_total_pipeline", "true");
            sessionStorage.setItem("crm_last_stage_filter_val", val);
            sessionStorage.setItem("crm_last_stage_filter_name", selectedText);
            sessionStorage.setItem("crm_last_employee_filter_val", currentEmp);
        } catch (e) { }

        // All stages (including Quotes, Sent, Negotiation, Order Expected, Won) maintain crm.lead list view
        let stageDomain = [];
        if (val !== "all") {
            const seq = parseInt(val, 10);
            stageDomain = [["x_stage_sequence", "=", seq]];
            if (seq !== 90) {
                stageDomain.push(["x_stage_sequence", "!=", 90]);
            }
        }
        const empDomain = currentEmp !== "all" ? ["|", ["user_id", "=", parseInt(currentEmp)], ["x_assign_to_id", "=", parseInt(currentEmp)]] : [];

        this.action.doAction({
            type: "ir.actions.act_window",
            name: val === "all" ? "All Pipeline Leads" : selectedText + " Leads & Deals",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ...stageDomain, ...empDomain],
            context: {
                ...ctx,
                from_total_pipeline: true,
                default_stage_filter_val: val,
                filter_employee_user_id: currentEmp,
                is_quote_stage: val !== "all" && parseInt(val, 10) >= 30,
            },
        }, { clearBreadcrumbs: true });
    },


    get showEmployeeFilter() {
        const viewType = this.env.config?.viewType;
        if (viewType !== "list" && viewType !== "kanban") return false;
        const resModel = this.env.searchModel?.resModel;
        const supportedModels = ['crm.lead', 'sale.order', 'equipment.master', 'service.ticket', 'amc.contract'];
        if (!supportedModels.includes(resModel)) return false;
        return (this.empFilterState?.accessibleEmployees || []).length > 1;
    },

    get accessibleEmployees() {
        return this.empFilterState?.accessibleEmployees || [];
    },

    get currentEmployeeFilter() {
        const ctx = this.env.searchModel?.context || {};
        return ctx.filter_employee_user_id || "all";
    },

    onEmployeeFilterChange(ev) {
        const val = ev.target.value;
        try {
            sessionStorage.setItem("crm_last_employee_filter_val", val);
        } catch (e) { }
        const searchModel = this.env.searchModel;
        if (!searchModel) return;

        const resModel = searchModel.resModel;
        const userField = resModel === 'service.ticket' ? 'engineer_id' : (resModel === 'amc.contract' ? 'create_uid' : 'user_id');

        // When a specific user is selected, filter strictly by currently assigned person / owner
        // NEVER include create_uid for leads/quotes: created-by does NOT mean assigned owner!
        let domain = [];
        if (val !== "all") {
            const uid = parseInt(val);
            if (resModel === 'crm.lead') {
                // When assigned, only the assigned employee sees the lead.
                // If not assigned yet, the creator/salesperson sees it.
                domain = [
                    '|',
                    '&', ['x_assign_to_id', '!=', false], ['x_assign_to_id', '=', uid],
                    '&', ['x_assign_to_id', '=', false], ['user_id', '=', uid]
                ];
            } else if (resModel === 'sale.order') {
                domain = [['user_id', '=', uid]];
            } else if (userField && userField !== 'create_uid') {
                domain = [[userField, '=', uid]];
            } else {
                domain = [['create_uid', '=', uid]];
            }
        }

        const actionService = this.action;
        const currentController = actionService.currentController;
        const currentAction = currentController?.action;
        if (currentAction) {
            // Find the underlying raw action XML/DB domain or clean base domain
            if (!window._crm_clean_base_domains) {
                window._crm_clean_base_domains = {};
            }
            const actionKey = currentAction.id || currentAction.xml_id || currentAction.name || resModel;
            if (!window._crm_clean_base_domains[actionKey]) {
                // Strip any existing employee filter domain fragments
                const raw = Array.isArray(currentAction.domain) ? currentAction.domain : [];
                let strippedEmp = false;
                const filtered = raw.filter(item => {
                    if (Array.isArray(item) && ['user_id', 'x_assign_to_id', 'create_uid', 'engineer_id'].includes(item[0])) {
                        strippedEmp = true;
                        return false;
                    }
                    return true;
                });
                window._crm_clean_base_domains[actionKey] = strippedEmp
                    ? filtered.filter(item => Array.isArray(item))
                    : filtered;
            }

            const baseDomain = [...window._crm_clean_base_domains[actionKey]];
            const newDomain = [...baseDomain, ...domain];
            const existingContext = currentAction.context || {};

            actionService.doAction({
                ...currentAction,
                domain: newDomain,
                context: {
                    ...existingContext,
                    filter_employee_user_id: val,
                }
            }, { clearBreadcrumbs: false });
        }
    }
});

// Safely override ControlPanel.prototype.pagerProps getter and setter using Object.defineProperty
const origPagerPropsDesc = Object.getOwnPropertyDescriptor(ControlPanel.prototype, "pagerProps") || {
    get() { return this.props.pagerProps; }
};

Object.defineProperty(ControlPanel.prototype, "pagerProps", {
    get() {
        const rawProps = this._customPagerProps || (origPagerPropsDesc.get ? origPagerPropsDesc.get.call(this) : this.props.pagerProps);
        const controller = this.action?.currentController;

        // Resilient resolution of model and record id (including immediately on F5 refresh from URL hash)
        let resModel = this.env.searchModel?.resModel || controller?.props?.resModel || window.__crm_current_form_model;
        if (!resModel) {
            try {
                const m = window.location.hash.match(/[#&]model=([^&]+)/);
                if (m) resModel = decodeURIComponent(m[1]);
            } catch (e) { }
        }

        let currentResId = controller?.model?.root?.resId || controller?.props?.resId;
        if (!currentResId) {
            try {
                const m = window.location.hash.match(/[#&]id=(\d+)/);
                if (m) currentResId = parseInt(m[1], 10);
            } catch (e) { }
        }

        let isFormView = this.env.config?.viewType === "form" || controller?.props?.type === "form";
        if (!isFormView && (window.location.hash.includes("view_type=form") || window.location.hash.includes("id="))) {
            isFormView = true;
        }

        // Multi-record view (List / Kanban): continuously cache active record IDs
        if (resModel && rawProps && rawProps.total > 1) {
            try {
                let ids = [];
                const root = controller?.model?.root;
                if (root?.records?.length > 0) {
                    ids = root.records.map((r) => r.resId).filter(Boolean);
                } else if (root?.groups?.length > 0) {
                    for (const grp of root.groups) {
                        if (grp.list?.records?.length > 0) {
                            ids.push(...grp.list.records.map((r) => r.resId).filter(Boolean));
                        }
                    }
                }
                if (ids.length > 1) {
                    sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(ids));
                    window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                    window.__crm_cached_res_ids[resModel] = ids;

                    const ctx = this.env.searchModel?.context || {};
                    const currentStageVal = ctx.default_stage_filter_val || sessionStorage.getItem("crm_last_stage_filter_val") || "all";

                    // Cache specific stage IDs vs Total Pipeline IDs
                    sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(ids));
                    window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                    window.__crm_cached_res_ids[resModel] = ids;

                    if (this.isTotalPipelineView || ctx.from_total_pipeline) {
                        sessionStorage.setItem("crm_from_total_pipeline", "true");
                        if (currentStageVal === "all") {
                            sessionStorage.setItem("crm_active_pipeline_ids", JSON.stringify(ids));
                        } else {
                            sessionStorage.setItem("crm_stage_ids_" + currentStageVal, JSON.stringify(ids));
                        }
                    } else if (currentStageVal && currentStageVal !== "all") {
                        sessionStorage.setItem("crm_stage_ids_" + currentStageVal, JSON.stringify(ids));
                    }
                }
            } catch (e) { }
            return rawProps;
        }

        // Form View: if Odoo already has active list pager with multiple records, preserve it natively!
        if (isFormView && resModel) {
            if (rawProps && rawProps.total > 1 && controller?.model?.root?.resIds?.length > 1) {
                return rawProps;
            }

            window.__crm_current_form_model = resModel;
            let activeIds = null;
            const fromTotalPipeline = sessionStorage.getItem("crm_from_total_pipeline") === "true";

            // Resolve stage for the current record across all 10 stages
            let recordStage = null;
            const lastStageVal = sessionStorage.getItem("crm_last_stage_filter_val") || "all";
            if (lastStageVal && lastStageVal !== "all") {
                recordStage = lastStageVal;
            } else if (currentResId) {
                const taggedStage = sessionStorage.getItem("crm_record_stage_" + currentResId);
                if (taggedStage && taggedStage !== "all" && lastStageVal !== "all") {
                    recordStage = taggedStage;
                }
            }

            try {
                // 1. If record belongs to any of the 10 stages, strictly use that stage's exact IDs matching the model
                if (recordStage && recordStage !== "all") {
                    if (resModel === "sale.order") {
                        const quoteStored = sessionStorage.getItem("crm_stage_quote_ids_" + recordStage) || sessionStorage.getItem("crm_active_res_ids_sale.order");
                        if (quoteStored) {
                            try {
                                const parsedQuote = JSON.parse(quoteStored);
                                if (Array.isArray(parsedQuote) && parsedQuote.length > 0 && (!currentResId || parsedQuote.map(Number).includes(Number(currentResId)))) {
                                    activeIds = parsedQuote.map(Number).filter(Boolean);
                                }
                            } catch (e) { }
                        }
                    } else {
                        const stageStored = sessionStorage.getItem("crm_stage_ids_" + recordStage);
                        if (stageStored) {
                            try {
                                const parsedStage = JSON.parse(stageStored);
                                if (Array.isArray(parsedStage) && parsedStage.length > 0 && (!currentResId || parsedStage.map(Number).includes(Number(currentResId)))) {
                                    activeIds = parsedStage.map(Number).filter(Boolean);
                                }
                            } catch (e) { }
                        }
                    }

                    // If not in cache, fetch exact stage IDs via ORM
                    if (!activeIds && this.orm && !window.__crm_fetching_stage_ids?.[recordStage]) {
                        window.__crm_fetching_stage_ids = window.__crm_fetching_stage_ids || {};
                        window.__crm_fetching_stage_ids[recordStage] = true;

                        const quoteStageMap = { "30": "draft", "35": "sent", "40": "negotiation", "50": "order_expected", "90": "won" };
                        const isQuote = quoteStageMap[recordStage];
                        const stageModel = resModel;
                        const stageDomain = (resModel === "sale.order")
                            ? (isQuote ? [["x_quote_stage", "=", isQuote], (isQuote === "won" ? ["state", "!=", "cancel"] : ["state", "not in", ["sale", "cancel"]])] : [["state", "!=", "cancel"]])
                            : [["active", "=", true], ["x_stage_sequence", "=", parseInt(recordStage)]];

                        this.orm.search(stageModel, stageDomain, { limit: 1000 }).then((searchRes) => {
                            window.__crm_fetching_stage_ids[recordStage] = false;
                            if (Array.isArray(searchRes) && searchRes.length > 0) {
                                sessionStorage.setItem("crm_stage_ids_" + recordStage, JSON.stringify(searchRes));
                                if (controller?.model?.root) {
                                    try { controller.model.root.resIds = searchRes; } catch (e) { }
                                }
                                this.render();
                            }
                        }).catch(() => {
                            window.__crm_fetching_stage_ids[recordStage] = false;
                        });
                    }
                }

                // 2. Fallback to Total Pipeline or model-specific cached IDs only if not a specific stage
                if (!activeIds && !recordStage) {
                    const pipeStored = sessionStorage.getItem("crm_active_pipeline_ids");
                    if (pipeStored) {
                        try {
                            const parsedPipe = JSON.parse(pipeStored);
                            if (Array.isArray(parsedPipe) && parsedPipe.length > 1) {
                                activeIds = parsedPipe.map(Number).filter(Boolean);
                            }
                        } catch (e) { }
                    }
                    if (!activeIds) {
                        const stored = sessionStorage.getItem("crm_active_res_ids_" + resModel);
                        if (stored) {
                            const parsed = JSON.parse(stored);
                            if (Array.isArray(parsed) && parsed.length > 1) {
                                const parsedNums = parsed.map(Number).filter(Boolean);
                                if (!currentResId || parsedNums.includes(Number(currentResId))) {
                                    activeIds = parsedNums;
                                } else {
                                    activeIds = [Number(currentResId), ...parsedNums];
                                }
                            }
                        }
                    }
                }
            } catch (e) { }

            if (!activeIds && !recordStage && window.__crm_cached_res_ids?.[resModel]?.length > 1) {
                activeIds = window.__crm_cached_res_ids[resModel];
            }

            // If not found in cache (e.g. after hard reload), fetch IDs via ORM in background and re-render ControlPanel
            if (!activeIds && this.orm && !window.__crm_fetching_ids?.[resModel]) {
                window.__crm_fetching_ids = window.__crm_fetching_ids || {};
                window.__crm_fetching_ids[resModel] = true;
                const domain = controller?.props?.domain || [];
                this.orm.search(resModel, domain, { limit: 1000 }).then((searchRes) => {
                    window.__crm_fetching_ids[resModel] = false;
                    if (Array.isArray(searchRes) && searchRes.length > 1) {
                        sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(searchRes));
                        window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                        window.__crm_cached_res_ids[resModel] = searchRes;
                        if (controller?.model?.root) {
                            try { controller.model.root.resIds = searchRes; } catch (e) { }
                        }
                        this.render();
                    }
                }).catch(() => {
                    window.__crm_fetching_ids[resModel] = false;
                });
            }

            if (activeIds && activeIds.length > 1) {
                const currentIndex = currentResId ? activeIds.indexOf(Number(currentResId)) : 0;
                const offset = currentIndex >= 0 ? currentIndex : 0;

                if (controller?.model?.root) {
                    try {
                        controller.model.root.resIds = activeIds;
                    } catch (e) { }
                }
                if (controller?.props) {
                    try {
                        controller.props.resIds = activeIds;
                    } catch (e) { }
                }

                return {
                    offset: offset,
                    limit: 1,
                    total: activeIds.length,
                    onUpdate: async (newOffset) => {
                        const offsetIndex = (typeof newOffset === "object" && newOffset !== null) ? newOffset.offset : newOffset;
                        if (offsetIndex < 0 || offsetIndex >= activeIds.length) {
                            if (this.env?.services?.notification) {
                                this.env.services.notification.add(_t("The requested record is not available."), { type: "warning" });
                            }
                            return;
                        }
                        const targetId = activeIds[offsetIndex];
                        if (!targetId) {
                            if (this.env?.services?.notification) {
                                this.env.services.notification.add(_t("The requested record is not available."), { type: "warning" });
                            }
                            return;
                        }

                        // Verify target record exists in database before loading
                        const orm = controller?.env?.services?.orm || this.orm;
                        if (orm && resModel && targetId) {
                            try {
                                const count = await orm.searchCount(resModel, [["id", "=", targetId]]);
                                if (count === 0) {
                                    if (this.env?.services?.notification) {
                                        this.env.services.notification.add(_t("The requested record is not available or has been deleted."), { type: "warning" });
                                    }
                                    activeIds = activeIds.filter((id) => id !== targetId);
                                    return;
                                }
                            } catch (e) { }
                        }

                        if (controller?.model?.root) {
                            try { controller.model.root.resIds = activeIds; } catch (e) { }
                        }
                        if (controller?.props) {
                            try { controller.props.resIds = activeIds; } catch (e) { }
                        }

                        // Load target record directly without letting onPagerUpdate receive undefined
                        if (controller?.model?.root?.load) {
                            try {
                                await controller.model.root.load({ resId: targetId });
                                if (controller?.props) {
                                    try { controller.props.resId = targetId; } catch (e) { }
                                }
                                if (controller?.env?.services?.router?.pushState) {
                                    try { controller.env.services.router.pushState({ id: targetId }); } catch (e) { }
                                }
                                try { controller.render(true); } catch (e) { }
                                this.render();
                            } catch (e) {
                                console.warn("CRM Pager: skipping missing record", targetId);
                            }
                            return;
                        }

                        const actService = this.action || window.__crm_action_service || controller?.env?.services?.action;
                        if (actService?.switchView) {
                            try {
                                await actService.switchView("form", { resId: targetId });
                                return;
                            } catch (e) { }
                        } else if (actService?.doAction) {
                            try {
                                await actService.doAction({
                                    type: "ir.actions.act_window",
                                    res_model: resModel,
                                    res_id: targetId,
                                    views: [[false, "form"]],
                                }, { clearBreadcrumbs: false });
                                return;
                            } catch (e) { }
                        }
                    },
                };
            }
        }

        return rawProps;
    },
    set(val) {
        this._customPagerProps = val;
    },
    configurable: true,
    enumerable: true,
});

// ── Universal Navigation Helper to Return to Respective List/Pipeline Views ──
function navigateBackFromForm(resModel, actionService) {
    if (!actionService) actionService = window.__crm_action_service;
    if (!actionService) return;

    const stageNamesMap = {
        "all": "All Pipeline",
        "0": "Lead",
        "5": "Contacted",
        "7": "Tech. Discussion",
        "10": "Qualified",
        "20": "Opportunity",
        "30": "Quotes",
        "35": "Sent",
        "40": "Negotiation",
        "50": "Order Expected",
        "90": "Won"
    };

    // Check if this record originated from Total Pipeline or a Pipeline Stage
    const fromTotalPipeline = sessionStorage.getItem("crm_from_total_pipeline") === "true";
    let lastStageVal = "all";
    let lastStageName = "All Pipeline";
    let lastEmp = "all";
    try {
        lastStageVal = sessionStorage.getItem("crm_last_stage_filter_val") || "all";
        lastStageName = sessionStorage.getItem("crm_last_stage_filter_name") || stageNamesMap[lastStageVal] || "All Pipeline";
        lastEmp = sessionStorage.getItem("crm_last_employee_filter_val") || "all";
    } catch (e) { }

    // Check if the current record was tagged with its origin stage
    const controller = actionService.currentController;
    const curResId = controller?.model?.root?.resId || controller?.props?.resId;
    if (curResId && lastStageVal !== "all") {
        const recStage = sessionStorage.getItem("crm_record_stage_" + curResId);
        if (recStage && recStage !== "all") {
            lastStageVal = recStage;
            lastStageName = stageNamesMap[recStage] || lastStageName;
        }
    }

    // Returning from crm.lead or sale.order: Maintain crm.lead list view
    if (resModel === "crm.lead" || (resModel === "sale.order" && fromTotalPipeline)) {
        const stageTitle = stageNamesMap[lastStageVal] || lastStageName || "Pipeline";
        let stageDomain = [];
        if (lastStageVal && lastStageVal !== "all") {
            const seq = parseInt(lastStageVal, 10);
            stageDomain = [["x_stage_sequence", "=", seq]];
            if (seq !== 90) {
                stageDomain.push(["x_stage_sequence", "!=", 90]);
            }
        }
        const empDomain = (lastEmp && lastEmp !== "all") ? ["|", ["user_id", "=", parseInt(lastEmp)], ["x_assign_to_id", "=", parseInt(lastEmp)]] : [];

        actionService.doAction({
            type: "ir.actions.act_window",
            name: lastStageVal === "all" ? "All Pipeline Leads" : stageTitle + " Leads & Deals",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ...stageDomain, ...empDomain],
            context: {
                from_total_pipeline: true,
                default_stage_filter_val: lastStageVal || "all",
                filter_employee_user_id: lastEmp || "all",
                is_quote_stage: lastStageVal !== "all" && parseInt(lastStageVal, 10) >= 30,
            },
        }, { clearBreadcrumbs: true });
        return;
    }

    try { sessionStorage.removeItem("crm_from_total_pipeline"); } catch (e) { }

    if (resModel === "sale.order") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Quotations",
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
        }, { clearBreadcrumbs: true });
    } else if (resModel === "crm.lead") {
        const controller = actionService.currentController;
        const rootData = controller?.model?.root?.data || {};
        const stageSeq = rootData.x_stage_sequence;
        let lastStageVal = null;
        let lastStageName = null;
        let lastEmp = null;
        try {
            lastStageVal = sessionStorage.getItem("crm_last_stage_filter_val");
            lastStageName = sessionStorage.getItem("crm_last_stage_filter_name");
            lastEmp = sessionStorage.getItem("crm_last_employee_filter_val");
        } catch (e) { }

        let filterVal = lastStageVal;
        if ((!filterVal || filterVal === "all") && stageSeq !== undefined && stageSeq !== false) {
            filterVal = stageSeq.toString();
        }

        const stageDomain = (filterVal && filterVal !== "all") ? [["x_stage_sequence", "=", parseInt(filterVal)]] : [];
        const empDomain = (lastEmp && lastEmp !== "all") ? ["|", ["user_id", "=", parseInt(lastEmp)], ["x_assign_to_id", "=", parseInt(lastEmp)]] : [];

        actionService.doAction({
            type: "ir.actions.act_window",
            name: (lastStageName || "Pipeline") + " Leads",
            res_model: "crm.lead",
            views: [[false, "list"], [false, "form"]],
            domain: [["active", "=", true], ...stageDomain, ...empDomain],
            context: {
                from_total_pipeline: true,
                default_stage_filter_val: filterVal || "all",
                filter_employee_user_id: lastEmp || "all",
            },
        }, { clearBreadcrumbs: true });
    } else if (resModel === "service.ticket.voucher.batch") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Voucher Submissions",
            res_model: "service.ticket.voucher.batch",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "service.ticket") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Service Tickets",
            res_model: "service.ticket",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "equipment.master") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Equipment Master",
            res_model: "equipment.master",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "amc.contract") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "AMC Contracts",
            res_model: "amc.contract",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "crm.task.management") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Task Management",
            res_model: "crm.task.management",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "exhibition.contact") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Exhibition Contacts",
            res_model: "exhibition.contact",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "res.partner") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Customers",
            res_model: "res.partner",
            views: [[false, "list"], [false, "form"]],
            domain: [["is_company", "=", true]],
        }, { clearBreadcrumbs: true });
    } else if (resModel === "product.template") {
        actionService.doAction("sale.product_template_action", { clearBreadcrumbs: true });
    } else if (resModel === "ir.sequence") {
        window.history.back();
    } else if (resModel === "res.users") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Users",
            res_model: "res.users",
            views: [[false, "list"], [false, "form"]],
            domain: [["share", "=", false]],
        }, { clearBreadcrumbs: true });
    } else if (resModel === "hr.job") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Roles & Groups",
            res_model: "hr.job",
            views: [[false, "list"], [false, "form"]],
            domain: [],
            context: { active_test: false },
        }, { clearBreadcrumbs: true });
    } else if (resModel === "hr.employee") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Employees",
            res_model: "hr.employee",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "hr.department") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Departments",
            res_model: "hr.department",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel === "hr.employee.category") {
        actionService.doAction({
            type: "ir.actions.act_window",
            name: "Employee Tags",
            res_model: "hr.employee.category",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else if (resModel) {
        actionService.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        }, { clearBreadcrumbs: true });
    } else {
        window.history.back();
    }

    // ── Maintain Record IDs in SessionStorage for Pager Persistence Across Refresh ──
    patch(ListController.prototype, {
        setup() {
            super.setup(...arguments);
            const stageNamesMap = {
                "all": "All Pipeline",
                "0": "Lead",
                "5": "Contacted",
                "7": "Tech. Discussion",
                "10": "Qualified",
                "20": "Opportunity",
                "30": "Quotes",
                "35": "Sent",
                "40": "Negotiation",
                "50": "Order Expected",
                "90": "Won"
            };

            const detectCurrentStage = () => {
                const domain = this.props.domain || this.env.searchModel?.domain || [];
                let detectedStage = null;
                if (Array.isArray(domain)) {
                    for (const cond of domain) {
                        if (Array.isArray(cond)) {
                            if (cond[0] === "x_stage_sequence" && cond[1] === "=") {
                                detectedStage = String(cond[2]);
                                break;
                            }
                            if (cond[0] === "x_quote_stage" && cond[1] === "=") {
                                const revMap = { draft: "30", sent: "35", negotiation: "40", order_expected: "50", won: "90" };
                                detectedStage = revMap[cond[2]] || "30";
                                break;
                            }
                        }
                    }
                }
                return detectedStage;
            };

            const saveListIds = () => {
                try {
                    const resModel = this.model?.root?.resModel || this.props?.resModel;
                    const records = this.model?.root?.records;
                    const ctx = this.props.context || this.env.searchModel?.context || {};
                    const detected = detectCurrentStage();

                    if (detected !== null) {
                        sessionStorage.setItem("crm_from_total_pipeline", "true");
                        sessionStorage.setItem("crm_last_stage_filter_val", detected);
                        sessionStorage.setItem("crm_last_stage_filter_name", stageNamesMap[detected] || "Pipeline");
                    } else if (ctx.from_total_pipeline) {
                        sessionStorage.setItem("crm_from_total_pipeline", "true");
                        if (ctx.default_stage_filter_val) {
                            sessionStorage.setItem("crm_last_stage_filter_val", ctx.default_stage_filter_val);
                            sessionStorage.setItem("crm_last_stage_filter_name", stageNamesMap[ctx.default_stage_filter_val] || "Pipeline");
                        } else {
                            sessionStorage.setItem("crm_last_stage_filter_val", "all");
                            sessionStorage.setItem("crm_last_stage_filter_name", "All Pipeline");
                        }
                        if (ctx.filter_employee_user_id) {
                            sessionStorage.setItem("crm_last_employee_filter_val", ctx.filter_employee_user_id);
                        }
                    } else if (resModel !== "crm.lead" && resModel !== "sale.order") {
                        sessionStorage.removeItem("crm_from_total_pipeline");
                    }

                    if (resModel && records && records.length > 0) {
                        const ids = records.map((r) => r.resId).filter(Boolean);
                        if (ids.length > 0) {
                            sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(ids));
                            window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                            window.__crm_cached_res_ids[resModel] = ids;
                            const effectiveStage = detected || ctx.default_stage_filter_val || "all";
                            if (effectiveStage !== "all") {
                                sessionStorage.setItem("crm_stage_ids_" + effectiveStage, JSON.stringify(ids));
                            } else {
                                sessionStorage.setItem("crm_active_pipeline_ids", JSON.stringify(ids));
                            }
                        }
                    }
                } catch (e) { }
            };
            onMounted(() => {
                saveListIds();
            });
            onWillUnmount(() => {
                saveListIds();
            });
        },
        async openRecord(record) {
            try {
                const orm = this.env?.services?.orm;
                const resModel = this.model?.root?.resModel || this.props?.resModel;

                // Verify record exists in database before opening (filters out deleted records like 173)
                if (orm && resModel && record?.resId) {
                    try {
                        const count = await orm.searchCount(resModel, [["id", "=", record.resId]]);
                        if (count === 0) {
                            if (this.env?.services?.notification) {
                                this.env.services.notification.add(_t("This record is not available or has been deleted."), { type: "warning" });
                            }
                            if (this.model?.root?.load) {
                                await this.model.root.load();
                            }
                            return;
                        }
                    } catch (e) { }
                }
                const records = this.model?.root?.records;
                const ctx = this.props.context || this.env.searchModel?.context || {};
                const domain = this.props.domain || this.env.searchModel?.domain || [];
                let detected = null;
                if (Array.isArray(domain)) {
                    for (const cond of domain) {
                        if (Array.isArray(cond)) {
                            if (cond[0] === "x_stage_sequence" && cond[1] === "=") {
                                detected = String(cond[2]);
                                break;
                            }
                            if (cond[0] === "x_quote_stage" && cond[1] === "=") {
                                const revMap = { draft: "30", sent: "35", negotiation: "40", order_expected: "50", won: "90" };
                                detected = revMap[cond[2]] || "30";
                                break;
                            }
                        }
                    }
                }

                const stageNamesMap = {
                    "all": "All Pipeline",
                    "0": "Lead",
                    "5": "Contacted",
                    "7": "Tech. Discussion",
                    "10": "Qualified",
                    "20": "Opportunity",
                    "30": "Quotes",
                    "35": "Sent",
                    "40": "Negotiation",
                    "50": "Order Expected",
                    "90": "Won"
                };

                const targetStage = detected || ctx.default_stage_filter_val || "all";
                if (ctx.from_total_pipeline || targetStage !== "all") {
                    sessionStorage.setItem("crm_from_total_pipeline", "true");
                }
                sessionStorage.setItem("crm_last_stage_filter_val", targetStage);
                sessionStorage.setItem("crm_last_stage_filter_name", stageNamesMap[targetStage] || "Pipeline");
                if (record?.resId) {
                    sessionStorage.setItem("crm_record_stage_" + record.resId, targetStage);
                }

                if (resModel && records && records.length > 0) {
                    const ids = records.map((r) => r.resId).filter(Boolean);
                    if (ids.length > 0) {
                        sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(ids));
                        window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                        window.__crm_cached_res_ids[resModel] = ids;
                        if (targetStage !== "all") {
                            const stageSeq = parseInt(targetStage, 10);
                            if (resModel === "crm.lead" && stageSeq >= 30) {
                                sessionStorage.setItem("crm_stage_lead_ids_" + targetStage, JSON.stringify(ids));
                            } else {
                                sessionStorage.setItem("crm_stage_ids_" + targetStage, JSON.stringify(ids));
                            }
                        } else {
                            sessionStorage.setItem("crm_active_pipeline_ids", JSON.stringify(ids));
                        }
                    }
                }

                // For the 5 Quote Stages (Quotes:30, Sent:35, Negotiation:40, Order Expected:50, Won:90), open record directly as Quotation (sale.order)
                if (resModel === "crm.lead" && record?.resId) {
                    const leadId = record.resId;
                    const orm = this.env?.services?.orm;
                    const action = this.actionService || this.action || this.env?.services?.action || window.__crm_action_service;

                    let seq = 0;
                    if (record.data?.x_stage_sequence !== undefined && record.data.x_stage_sequence !== false) {
                        seq = parseInt(record.data.x_stage_sequence, 10);
                    } else if (targetStage && targetStage !== "all") {
                        seq = parseInt(targetStage, 10);
                    }

                    if ((!seq || isNaN(seq)) && orm) {
                        try {
                            const lRes = await orm.read("crm.lead", [leadId], ["x_stage_sequence"]);
                            if (lRes && lRes[0] && lRes[0].x_stage_sequence) {
                                seq = parseInt(lRes[0].x_stage_sequence, 10);
                            }
                        } catch (e) { }
                    }

                    const isQuoteStage = Boolean(ctx.is_quote_stage || (seq && seq >= 30));

                    if (isQuoteStage && orm && action) {
                        const leadIds = records && records.length > 0 ? records.map((r) => r.resId).filter(Boolean) : [leadId];
                        const quotes = await orm.searchRead(
                            "sale.order",
                            [["opportunity_id", "in", leadIds]],
                            ["id", "opportunity_id"],
                            { order: "id desc" }
                        );

                        const leadToQuote = {};
                        if (quotes && quotes.length > 0) {
                            for (const q of quotes) {
                                const oppId = Array.isArray(q.opportunity_id) ? q.opportunity_id[0] : q.opportunity_id;
                                if (oppId && !leadToQuote[oppId]) {
                                    leadToQuote[oppId] = q.id;
                                }
                            }
                        }

                        const targetQuoteId = leadToQuote[leadId];
                        if (targetQuoteId) {
                            const quoteIds = leadIds.map((lid) => leadToQuote[lid]).filter(Boolean);
                            const stageVal = String(seq || 30);
                            sessionStorage.setItem("crm_from_total_pipeline", "true");
                            sessionStorage.setItem("crm_last_stage_filter_val", stageVal);
                            sessionStorage.setItem("crm_last_stage_filter_name", stageNamesMap[stageVal] || "Quotes");
                            sessionStorage.setItem("crm_record_stage_" + targetQuoteId, stageVal);
                            sessionStorage.setItem("crm_stage_quote_ids_" + stageVal, JSON.stringify(quoteIds));
                            sessionStorage.setItem("crm_active_res_ids_sale.order", JSON.stringify(quoteIds));
                            window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                            window.__crm_cached_res_ids["sale.order"] = quoteIds;

                            return action.doAction({
                                type: "ir.actions.act_window",
                                name: "Quotation",
                                res_model: "sale.order",
                                res_id: targetQuoteId,
                                resIds: quoteIds,
                                views: [[false, "form"]],
                                context: {
                                    ...ctx,
                                    from_total_pipeline: true,
                                    default_stage_filter_val: stageVal,
                                    active_ids: quoteIds,
                                    res_ids: quoteIds,
                                },
                            });
                        }
                    }
                }
            } catch (e) { }
            return super.openRecord ? super.openRecord(...arguments) : undefined;
        },
    });

    patch(KanbanController.prototype, {
        setup() {
            super.setup(...arguments);
            const saveKanbanIds = () => {
                try {
                    const resModel = this.model?.root?.resModel || this.props?.resModel;
                    let ids = [];
                    const root = this.model?.root;
                    if (root?.records?.length > 0) {
                        ids = root.records.map((r) => r.resId).filter(Boolean);
                    } else if (root?.groups?.length > 0) {
                        for (const grp of root.groups) {
                            if (grp.list?.records?.length > 0) {
                                ids.push(...grp.list.records.map((r) => r.resId).filter(Boolean));
                            }
                        }
                    }
                    if (resModel && ids.length > 0) {
                        sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(ids));
                        window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                        window.__crm_cached_res_ids[resModel] = ids;
                    }
                } catch (e) { }
            };
            onMounted(saveKanbanIds);
            onWillUnmount(saveKanbanIds);
        },
        async openRecord(record) {
            try {
                const orm = this.env?.services?.orm;
                const resModel = this.model?.root?.resModel || this.props?.resModel;

                // Verify record exists in database before opening (filters out deleted records like 173)
                if (orm && resModel && record?.resId) {
                    try {
                        const count = await orm.searchCount(resModel, [["id", "=", record.resId]]);
                        if (count === 0) {
                            if (this.env?.services?.notification) {
                                this.env.services.notification.add(_t("This record is not available or has been deleted."), { type: "warning" });
                            }
                            if (this.model?.root?.load) {
                                await this.model.root.load();
                            }
                            return;
                        }
                    } catch (e) { }
                }
                const ctx = this.props?.context || this.env?.searchModel?.context || {};
                let ids = [];
                const root = this.model?.root;
                if (root?.records?.length > 0) {
                    ids = root.records.map((r) => r.resId).filter(Boolean);
                } else if (root?.groups?.length > 0) {
                    for (const grp of root.groups) {
                        if (grp.list?.records?.length > 0) {
                            ids.push(...grp.list.records.map((r) => r.resId).filter(Boolean));
                        }
                    }
                }
                if (resModel && ids.length > 0) {
                    sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(ids));
                    window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                    window.__crm_cached_res_ids[resModel] = ids;
                }
            } catch (e) { }
            return super.openRecord ? super.openRecord(...arguments) : undefined;
        },
    });

    patch(FormController.prototype, {
        setup() {
            super.setup(...arguments);
            this.actionService = this.env?.services?.action || this.action;
            const orm = this.env?.services?.orm;
            const resModel = this.props.resModel;
            const currentResId = this.props.resId;

            // Restore resIds on refresh so pager shows full record count immediately on initial render
            if (resModel && currentResId) {
                onWillStart(async () => {
                    let restoredIds = null;
                    const fromTotalPipeline = sessionStorage.getItem("crm_from_total_pipeline") === "true";
                    const lastStageVal = sessionStorage.getItem("crm_last_stage_filter_val") || "all";
                    try {
                        if (fromTotalPipeline && lastStageVal !== "all") {
                            if (resModel === "sale.order") {
                                const quoteStored = sessionStorage.getItem("crm_stage_quote_ids_" + lastStageVal) || sessionStorage.getItem("crm_active_res_ids_sale.order");
                                if (quoteStored) {
                                    try {
                                        const parsedQuote = JSON.parse(quoteStored);
                                        if (Array.isArray(parsedQuote) && parsedQuote.length > 1 && parsedQuote.includes(currentResId)) {
                                            restoredIds = parsedQuote;
                                        }
                                    } catch (e) { }
                                }
                            } else {
                                const stageStored = sessionStorage.getItem("crm_stage_ids_" + lastStageVal);
                                if (stageStored) {
                                    try {
                                        const parsedStage = JSON.parse(stageStored);
                                        if (Array.isArray(parsedStage) && parsedStage.length > 1 && parsedStage.includes(currentResId)) {
                                            restoredIds = parsedStage;
                                        }
                                    } catch (e) { }
                                }
                            }
                        }
                        if (!restoredIds && fromTotalPipeline && lastStageVal === "all") {
                            const pipeStored = sessionStorage.getItem("crm_active_pipeline_ids");
                            if (pipeStored) {
                                const parsedPipe = JSON.parse(pipeStored);
                                if (Array.isArray(parsedPipe) && parsedPipe.length > 1 && parsedPipe.includes(currentResId)) {
                                    restoredIds = parsedPipe;
                                }
                            }
                        }
                        if (!restoredIds) {
                            const stored = sessionStorage.getItem("crm_active_res_ids_" + resModel);
                            if (stored) {
                                const parsed = JSON.parse(stored);
                                if (Array.isArray(parsed) && parsed.length > 1 && parsed.includes(currentResId)) {
                                    restoredIds = parsed;
                                }
                            }
                        }
                    } catch (e) { }

                    if (!restoredIds && orm) {
                        try {
                            const domain = this.props.domain || [];
                            const searchRes = await orm.search(resModel, domain, { limit: 1000 });
                            if (Array.isArray(searchRes) && searchRes.length > 1 && searchRes.includes(currentResId)) {
                                restoredIds = searchRes;
                                sessionStorage.setItem("crm_active_res_ids_" + resModel, JSON.stringify(restoredIds));
                            }
                        } catch (err) { }
                    }

                    if (restoredIds && restoredIds.length > 1) {
                        window.__crm_cached_res_ids = window.__crm_cached_res_ids || {};
                        window.__crm_cached_res_ids[resModel] = restoredIds;
                        if (this.model?.root) {
                            try {
                                this.model.root.resIds = restoredIds;
                            } catch (e) { }
                        }
                    }
                });
            }
        },

        async discard() {
            const actionService = this.actionService || this.action || this.env?.services?.action;

            // If inside a modal/dialog/wizard, simply close the dialog without redirecting to Dashboard
            if (this.props.close || this.env.config?.target === "new" || this.env.dialogData) {
                if (this.model?.root?.discard) await this.model.root.discard();
                if (typeof this.props.close === "function") {
                    this.props.close();
                } else if (typeof this.env.dialogData?.close === "function") {
                    this.env.dialogData.close();
                }
                return;
            }

            const isDirty = this.model?.root?.isDirty ? await this.model.root.isDirty() : false;
            const goBack = async () => {
                if (this.model?.root?.discard) await this.model.root.discard();
                const resModel = this.props.resModel;
                navigateBackFromForm(resModel, actionService);
            };

            if (isDirty) {
                this.dialogService.add(ConfirmationDialog, {
                    title: _t("Cancel changes?"),
                    body: _t("The changes you made will be lost. Do you want to cancel and go back?"),
                    confirmLabel: _t("Cancel"),
                    cancelLabel: _t("Stay Here"),
                    confirm: goBack,
                    cancel: () => { },
                });
                return;
            }
            await goBack();
        }
    });

    // Auto-dismiss floating popovers/menus when scrolling the page/form
    if (typeof window !== "undefined") {
        const handleScrollClose = (ev) => {
            try {
                // Never dismiss if any modal, dialog or wizard is currently active/open
                if (document.querySelector(".modal.show, .o_dialog, .o_technical_modal")) {
                    return;
                }

                const el = (ev && ev.target instanceof Element) ? ev.target : null;
                if (el && typeof el.closest === "function") {
                    if (
                        el.closest(".o_select_menu_menu") ||
                        el.closest(".o_field_selection_menu") ||
                        el.closest(".o-autocomplete--dropdown-menu") ||
                        el.closest(".ui-autocomplete") ||
                        el.closest(".dropdown-menu") ||
                        el.closest(".o_datetime_picker")
                    ) {
                        return;
                    }
                }

                // Close open select menus and dropdowns by clicking their active toggler
                const openTogglers = document.querySelectorAll(
                    '.o_select_menu_toggler[aria-expanded="true"], ' +
                    '.dropdown-toggle[aria-expanded="true"], ' +
                    '[aria-expanded="true"]'
                );
                if (openTogglers.length > 0) {
                    openTogglers.forEach(t => {
                        try { t.click(); } catch (e) { }
                    });
                } else {
                    // If an untracked popover is open, trigger click on body element (never document)
                    const openPopovers = document.querySelectorAll(".o_select_menu_menu, .o_field_selection_menu, .o_popover");
                    if (openPopovers.length > 0 && document.body) {
                        try { document.body.click(); } catch (e) { }
                    }
                }
            } catch (err) {
                // Silently ignore
            }
        };

        window.addEventListener("scroll", handleScrollClose, true);
        window.addEventListener("wheel", handleScrollClose, { capture: true, passive: true });
        window.addEventListener("touchmove", handleScrollClose, { capture: true, passive: true });

        // Handle Cross (Cancel) button clicks on Form Views to reliably navigate back
        document.addEventListener("click", async (ev) => {
            const cancelBtn = ev.target.closest(".o_form_button_cancel, .o_form_status_indicator_buttons .fa-times");
            if (!cancelBtn) return;
            if (cancelBtn.closest(".modal, .o_dialog")) return;

            ev.preventDefault();
            ev.stopPropagation();

            const actionService = window.__crm_action_service;
            const controller = actionService?.currentController;
            let resModel = controller?.props?.resModel || window.__crm_current_form_model;
            if (!resModel) {
                try {
                    resModel = new URLSearchParams(window.location.hash.substring(1)).get("model");
                } catch (e) { }
            }

            if (controller?.model?.root?.discard) {
                try { await controller.model.root.discard(); } catch (e) { }
            }

            navigateBackFromForm(resModel, actionService);
        }, true);
    }

    if (typeof window !== "undefined") {
        window.navigateBackFromForm = navigateBackFromForm;

        // Remove text 'New', 'Save', 'Discard' from DOM inside control panel and render clean icons
        let isUpdatingButtons = false;
        const cleanNewButtonsGlobally = () => {
            if (isUpdatingButtons) return;
            isUpdatingButtons = true;
            try {
                const btns = document.querySelectorAll(
                    ".o_control_panel_main_buttons .o_form_button_create, " +
                    ".o_control_panel_main_buttons .o_list_button_add, " +
                    ".o_control_panel_main_buttons .o-kanban-button-new, " +
                    ".o_control_panel_main_buttons button.btn-outline-primary"
                );
                btns.forEach((btn) => {
                    let foundText = false;
                    Array.from(btn.childNodes).forEach((node) => {
                        if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()) {
                            node.textContent = "";
                            foundText = true;
                        }
                    });
                    if (foundText || !btn.querySelector("i.fa-plus")) {
                        btn.innerHTML = '<i class="fa fa-plus" style="font-size: 0.95rem !important; color: #ffffff !important; line-height: 1 !important; display: inline-block !important;"></i>';
                    }
                });

                // Editable list Save button (Floppy disk icon)
                const saveBtns = document.querySelectorAll(
                    ".o_control_panel_main_buttons .o_list_button_save, " +
                    ".o_list_button_save"
                );
                saveBtns.forEach((btn) => {
                    let foundText = false;
                    Array.from(btn.childNodes).forEach((node) => {
                        if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()) {
                            node.textContent = "";
                            foundText = true;
                        }
                    });
                    if (foundText || !btn.querySelector("i.fa-floppy-o")) {
                        btn.innerHTML = '<i class="fa fa-floppy-o" style="font-size: 0.95rem !important; color: #ffffff !important; line-height: 1 !important; display: inline-block !important;"></i>';
                    }
                });

                // Editable list Discard button (Times / Cross icon)
                const discardBtns = document.querySelectorAll(
                    ".o_control_panel_main_buttons .o_list_button_discard, " +
                    ".o_list_button_discard"
                );
                discardBtns.forEach((btn) => {
                    let foundText = false;
                    Array.from(btn.childNodes).forEach((node) => {
                        if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()) {
                            node.textContent = "";
                            foundText = true;
                        }
                    });
                    if (foundText || !btn.querySelector("i.fa-times")) {
                        btn.innerHTML = '<i class="fa fa-times" style="font-size: 0.95rem !important; color: #334155 !important; line-height: 1 !important; display: inline-block !important;"></i>';
                    }
                });

                // Dedicated Import Screen Handling (Screen 1: Upload, Screen 2: Mapping)
                const isImportPage = window.location.href.includes("/import") ||
                    !!document.querySelector("input[name='ufile'], .o_import_file, .o_doc_link, .pt-3.pb-4.border-top") ||
                    (document.querySelector(".o_last_breadcrumb_item")?.textContent?.toLowerCase().includes("import") ?? false);

                if (isImportPage) {
                    if (!document.body.classList.contains("crm_import_active")) {
                        document.body.classList.add("crm_import_active");
                    }

                    const controlPanelBtns = document.querySelector(".o_control_panel_main_buttons");
                    if (controlPanelBtns) {
                        const allButtons = Array.from(controlPanelBtns.querySelectorAll("button"));

                        // Track configured buttons to ensure strictly ONE of each and zero duplicates
                        let testFound = false;
                        let importFound = false;
                        let loadFileFound = false;
                        let cancelFound = false;

                        allButtons.forEach((btn) => {
                            const t = btn.textContent.trim().toLowerCase();
                            const title = (btn.getAttribute("title") || "").toLowerCase();

                            // 1. TEST BUTTON
                            if (t === "test" || title === "test" || btn.classList.contains("o_import_test")) {
                                if (!testFound) {
                                    testFound = true;
                                    if (!btn.querySelector("i.fa-flask")) {
                                        btn.innerHTML = '<i class="fa fa-flask" style="font-size: 0.95rem !important; color: #ffffff !important; line-height: 1 !important; display: inline-block !important;"></i>';
                                    }
                                    if (btn.getAttribute("title") !== "Test") btn.setAttribute("title", "Test");
                                    if (btn.style.display !== "inline-flex") btn.style.setProperty("display", "inline-flex", "important");
                                } else {
                                    if (btn.style.display !== "none") btn.style.setProperty("display", "none", "important");
                                }
                            }
                            // 2. IMPORT BUTTON
                            else if (t === "import" || title === "import" || btn.classList.contains("o_import_import")) {
                                if (!importFound) {
                                    importFound = true;
                                    const dlIcon = btn.querySelector("i.fa-download");
                                    if (!dlIcon) {
                                        btn.innerHTML = '<i class="fa fa-download" style="font-size: 0.95rem !important; color: #0b3d91 !important; line-height: 1 !important; display: inline-block !important;"></i>';
                                    } else {
                                        dlIcon.style.setProperty("color", "#0b3d91", "important");
                                    }
                                    if (btn.getAttribute("title") !== "Import") btn.setAttribute("title", "Import");
                                    if (btn.style.display !== "inline-flex") btn.style.setProperty("display", "inline-flex", "important");
                                } else {
                                    if (btn.style.display !== "none") btn.style.setProperty("display", "none", "important");
                                }
                            }
                            // 3. LOAD DATA FILE BUTTON
                            else if (t.includes("data file") || t.includes("load") || t.includes("upload") || title.includes("data file") || btn.closest(".o_file_input") || btn.classList.contains("o_import_file")) {
                                if (!loadFileFound) {
                                    loadFileFound = true;
                                    if (!btn.querySelector("i.fa-cloud-upload")) {
                                        btn.innerHTML = '<i class="fa fa-cloud-upload" style="font-size: 0.95rem !important; color: #0b3d91 !important; line-height: 1 !important; display: inline-block !important;"></i>';
                                    }
                                    if (btn.getAttribute("title") !== "Load Data File") btn.setAttribute("title", "Load Data File");
                                    if (btn.style.display !== "inline-flex") btn.style.setProperty("display", "inline-flex", "important");
                                    const fileSpan = btn.closest(".o_file_input");
                                    if (fileSpan && fileSpan.style.display !== "inline-flex") {
                                        fileSpan.style.setProperty("display", "inline-flex", "important");
                                    }
                                } else {
                                    if (btn.style.display !== "none") btn.style.setProperty("display", "none", "important");
                                }
                            }
                            // 4. CANCEL BUTTON
                            else if (t === "cancel" || title === "cancel" || btn.classList.contains("o_import_cancel")) {
                                if (!cancelFound) {
                                    cancelFound = true;
                                    if (!btn.querySelector("i.fa-times")) {
                                        btn.innerHTML = '<i class="fa fa-times" style="font-size: 0.95rem !important; color: #475569 !important; line-height: 1 !important; display: inline-block !important;"></i>';
                                    }
                                    if (btn.getAttribute("title") !== "Cancel") btn.setAttribute("title", "Cancel");
                                    if (btn.style.display !== "inline-flex") btn.style.setProperty("display", "inline-flex", "important");
                                } else {
                                    if (btn.style.display !== "none") btn.style.setProperty("display", "none", "important");
                                }
                            }
                            // Any extra / duplicate button
                            else {
                                if (btn.style.display !== "none") btn.style.setProperty("display", "none", "important");
                            }
                        });
                    }

                    // Hide Help & FAQ & Template section on both screens
                    const helpSections = document.querySelectorAll(
                        ".pt-3.pb-4.border-top, .o_doc_link, a[href*='export_import_data'], a[href*='faq'], a[href*='FAQ'], .o_import_template_link, [class*='import_template'], a[href$='.xls']"
                    );
                    helpSections.forEach((el) => {
                        const target = el.matches(".pt-3.pb-4.border-top") ? el : (el.closest(".pt-3.pb-4.border-top, .border-top, .mb-3, .mb-4, .mt-3, .mt-4, .text-muted, div:not(.o_action_manager):not(.o_content):not(.o_control_panel)") || el);
                        if (target && target.style.display !== "none") {
                            target.style.setProperty("display", "none", "important");
                        }
                    });
                    document.querySelectorAll("h4, h5, p, span").forEach((el) => {
                        const text = el.textContent?.trim().toLowerCase() || "";
                        if (text === "help" || text.startsWith("need help?")) {
                            const target = el.closest(".pt-3.pb-4.border-top, .border-top, .mb-3, .mb-4, .mt-3, .mt-4, div:not(.o_action_manager):not(.o_content):not(.o_control_panel)") || el;
                            if (target && target.style.display !== "none") {
                                target.style.setProperty("display", "none", "important");
                            }
                        }
                    });
                } else {
                    if (document.body.classList.contains("crm_import_active")) {
                        document.body.classList.remove("crm_import_active");
                    }
                }
            } finally {
                isUpdatingButtons = false;
            }
        };

        const navObserver = new MutationObserver(() => {
            cleanNewButtonsGlobally();
        });

        if (document.body) {
            navObserver.observe(document.body, { childList: true, subtree: true });
            cleanNewButtonsGlobally();
        } else {
            document.addEventListener("DOMContentLoaded", () => {
                navObserver.observe(document.body, { childList: true, subtree: true });
                cleanNewButtonsGlobally();
            });
        }
    }

    patch(CalendarController.prototype, {
        setup() {
            super.setup(...arguments);
            const fixHeaderYear = () => {
                document.querySelectorAll(".o_calendar_header h5").forEach((h5) => {
                    if (h5.textContent) {
                        h5.textContent = h5.textContent.replace(/(\b\d{4})\s+\1\b/g, "$1");
                    }
                });
            };
            onMounted(fixHeaderYear);
        },
        get currentDate() {
            const res = super.currentDate;
            return typeof res === "string" ? res.replace(/(\b\d{4})\s+\1$/, "$1") : res;
        },
    });

    // PO Number: click badge to edit, blur to show badges
    document.addEventListener("click", (ev) => {
        const badgeBox = ev.target.closest(".crm_po_number_wrapper [name='x_po_number_badges_html']");
        if (badgeBox) {
            const wrapper = badgeBox.closest(".crm_po_number_wrapper");
            wrapper.classList.add("crm_editing");
            const inp = wrapper.querySelector("[name='x_po_number'] input");
            if (inp) {
                inp.focus();
                inp.selectionStart = inp.selectionEnd = inp.value.length;
            }
        }
    });
    document.addEventListener("focusout", (ev) => {
        const inp = ev.target.closest(".crm_po_number_wrapper [name='x_po_number'] input");
        if (inp) {
            const wrapper = inp.closest(".crm_po_number_wrapper");
            setTimeout(() => wrapper && wrapper.classList.remove("crm_editing"), 150);
        }
    });

    patch(Dropdown.prototype, {
        get isBottomSheet() {
            return false;
        },
    });