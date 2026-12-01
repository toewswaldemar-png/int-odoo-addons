import { describe, expect, test } from "@odoo/hoot";

import { DocumentFile, dragOutData } from "@int_filemanager/int_filemanager/document_file";

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

describe("the file of a document", () => {
    test("a drag out of the browser carries the type, the name and the address of the original", () => {
        const file = new DocumentFile({ id: 7, name: "a:b.docx", mimetype: "application/msword", checksum: "c", viewer_pdf_checksum: "p" });
        const [type, name, ...address] = dragOutData(file, "http://odoo.test/odoo").split(":");
        expect(type).toBe("application/msword");
        expect(name).toBe("a_b.docx");
        expect(address.join(":")).toMatch(/^http:\/\/odoo\.test\/web\/content\/int\.filemanager\.document\/7\/content\?/);
        expect(address.join(":")).toInclude("download=true");
    });

    test("a text file with a PDF to show is a PDF and not a text", () => {
        const plain = new DocumentFile({ id: 1, mimetype: "text/plain", size: 100, viewer_pdf_checksum: false });
        expect(plain.isText).toBe(true);
        expect(plain.isPdf).toBe(false);

        const invoice = new DocumentFile({ id: 1, mimetype: "text/plain", size: 100, viewer_pdf_checksum: "a".repeat(64) });
        expect(invoice.isPdf).toBe(true);
        expect(invoice.isText).toBe(false);
    });

    test("an office file is shown as a PDF only when it has a preview", () => {
        const waiting = new DocumentFile({ id: 1, mimetype: DOCX, viewer_pdf_checksum: false });
        expect(waiting.isPdf).toBe(false);
        expect(waiting.isViewable).toBe(false);
        const ready = new DocumentFile({ id: 1, mimetype: DOCX, viewer_pdf_checksum: "a".repeat(64) });
        expect(ready.isPdf).toBe(true);
        expect(ready.isViewable).toBe(true);
        expect(ready.urlRoute).toBe("/web/content/int.filemanager.document/1/viewer_pdf_content");
    });

    test("the download is the original, whatever the viewer shows", () => {
        const file = new DocumentFile({ id: 1, mimetype: DOCX, viewer_pdf_checksum: "a".repeat(64) });
        expect(file.downloadUrl).toMatch(/\/1\/content\?/);
    });
});
