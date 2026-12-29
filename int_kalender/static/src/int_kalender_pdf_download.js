import { download } from "@web/core/network/download";
import { registry } from "@web/core/registry";

registry.category("actions").add("int_kalender.pdf_download", async (env, action) => {
    env.services.ui.block();
    try {
        await download({ url: action.params.url, data: {} });
    } finally {
        env.services.ui.unblock();
    }
});
