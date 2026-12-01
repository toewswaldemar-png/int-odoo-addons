import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { documentFileFromRecord, thumbnailUrl } from "../../document_file";
import { useDocumentFileViewer } from "../../file_viewer/document_file_viewer";

const AVATAR_SIZE = 256;

/**
 * The preview of a document on its form, where the picture of a contact sits: the first page of a PDF, the
 * picture itself, or the icon of the type. A click shows the file in the viewer. A char field of the
 * record carries it (the checksum), as the records of the form need no field of their own for it.
 */
export class DocumentAvatarField extends Component {
    static template = "int_filemanager.DocumentAvatarField";
    static props = { ...standardFieldProps };

    setup() {
        this.fileViewer = useDocumentFileViewer();
    }

    get file() {
        return documentFileFromRecord(this.props.record);
    }

    get mimetype() {
        return this.props.record.data.mimetype;
    }

    /** The address of the small picture, only for an image or a PDF that has one. */
    get thumbnailUrl() {
        return thumbnailUrl(this.props.record, AVATAR_SIZE);
    }

    get isViewable() {
        return this.file.isViewable;
    }

    onClick() {
        if (this.isViewable) {
            this.fileViewer.open(this.file);
        }
    }
}

export const documentAvatarField = {
    component: DocumentAvatarField,
    displayName: _t("Document preview"),
    supportedTypes: ["char"],
    fieldDependencies: [
        { name: "name", type: "char" },
        { name: "mimetype", type: "char" },
        { name: "size", type: "float" },
        { name: "viewer_pdf_checksum", type: "char" },
        { name: "thumbnail_state", type: "selection" },
    ],
};

registry.category("fields").add("int_filemanager_document_avatar", documentAvatarField);
