from mxt_ai_sales.constants import CONFIG_DOCTYPES

app_name = "mxt_ai_sales"
app_title = "MXT AI Sales"
app_publisher = "MicroNXT Solutions"
app_description = "Industry-agnostic AI sales acquisition configuration for ERPNext"
app_email = ""
app_license = "Proprietary"
required_apps = ["frappe/erpnext"]

after_install = "mxt_ai_sales.install.after_install"
after_migrate = "mxt_ai_sales.install.after_migrate"
before_uninstall = "mxt_ai_sales.install.before_uninstall"
after_uninstall = "mxt_ai_sales.install.after_uninstall"

permission_query_conditions = {
	**{doctype: "mxt_ai_sales.permissions.config_query_conditions" for doctype in CONFIG_DOCTYPES},
	"AIS Campaign": "mxt_ai_sales.permissions.campaign_query_conditions",
	"AIS Prospect": "mxt_ai_sales.permissions.prospect_query_conditions",
	"AIS Follow-up Item": "mxt_ai_sales.permissions.follow_up_query_conditions",
}
has_permission = {
	**{doctype: "mxt_ai_sales.permissions.config_has_permission" for doctype in CONFIG_DOCTYPES},
	"AIS Campaign": "mxt_ai_sales.permissions.campaign_has_permission",
	"AIS Prospect": "mxt_ai_sales.permissions.prospect_has_permission",
	"AIS Follow-up Item": "mxt_ai_sales.permissions.follow_up_has_permission",
}

doctype_js = {"Lead": "public/js/lead_form.js"}
doctype_list_js = {"Lead": "public/js/lead_list.js"}

scheduler_events = {
	"hourly": ["mxt_ai_sales.research.scheduled_resume", "mxt_ai_sales.discovery.scheduled_resume"],
	"daily": [
		"mxt_ai_sales.hygiene.scheduled_audit",
		"mxt_ai_sales.followups.scheduled_generate",
	],
}
