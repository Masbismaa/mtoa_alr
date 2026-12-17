// contoh payload tabel link buat test. Bentuknya HARUS sama kayak
// app/services/entry_table_service.py:build_entry_table_payload (dijaga test Python test_entry_table_api.py)

export function makeRow(id, overrides = {}) {
  return {
    id,
    can_delete: false,
    can_move: false,
    title: `Link ${id}`,
    is_favorite: false,
    favorite_url: `/entries/${id}/favorite`,
    detail_url: `/entries/${id}?back=/entries/?run%3D1%23daftar_link`,
    category_label: "Web › SAP",
    category_url: "/categories/2",
    access_text: `https://link${id}.spindo.com`,
    description: "",
    entry_type: "Web",
    status: "unknown",
    status_label: "Not checked",
    status_title: "",
    attachment_count: 0,
    owner_name: "User Login",
    created_text: "05 Oct 2026, 14:30 WIB",
    ...overrides,
  };
}

const COLUMN_LIST = [
  { key: "title", label: "Title", width: 180, is_hideable: false, is_sortable: true, filter: { key: "title", kind: "text", value: "", option_list: [], is_locked: false } },
  { key: "category", label: "Category", width: 110, is_hideable: true, is_sortable: true, filter: null },
  { key: "access", label: "URL / Address", width: 170, is_hideable: true, is_sortable: true, filter: null },
  { key: "entry_type", label: "Type", width: 90, is_hideable: true, is_sortable: true, filter: { key: "entry_type", kind: "choice", value: "", option_list: [["Web", "Web"], ["Network", "Network"]], is_locked: false } },
  { key: "owner", label: "Created By", width: 110, is_hideable: true, is_sortable: true, filter: null },
];

export function makePayload(overrides = {}) {
  const rows = overrides.rows || [makeRow(1), makeRow(2), makeRow(3)];
  return {
    table_key: "entry",
    api_url: "/entries/table-data",
    page_url: "/entries/",
    layout_url: "/settings/table-layout",
    anchor: "daftar_link",
    columns: COLUMN_LIST.map((column) => ({ is_hidden: false, sort_state: null, next_sort: column.key, ...column })),
    layout: { hidden_list: [], width_dict: {} },
    default_layout: { hidden_list: [], width_dict: {} },
    default_width_dict: { title: 180, category: 110, access: 170, entry_type: 90, owner: 110 },
    sort: "",
    query: { run: ["1"] },
    page: 1,
    pages: 1,
    total: rows.length,
    page_list: [1],
    rows,
    is_filtered: false,
    heading: { icon: "link", text: `All links: ${rows.length}`, count_text: null },
    empty: null,
    export_url: "/export?run=1",
    export_attachment_url: "/export/attachments?run=1",
    bulk_delete_url: null,
    move_folder_url: "/entries/move-folder",
    folder_option_list: [{ id: "", label: "No folder" }, { id: 2, label: "Web › SAP" }, { id: 5, label: "Network" }],
    ...overrides,
  };
}

// balasan fetch palsu ala API ALR ({ is_success, message, data })
export function jsonResponse(data, status = 200, extra = {}) {
  const isSuccess = status >= 200 && status < 300;
  return {
    ok: isSuccess,
    status,
    redirected: false,
    json: async () => (isSuccess ? { is_success: true, message: "Success", data, error_list: [] }
      : { is_success: false, message: extra.message || "Failed", data: null, error_list: [] }),
    ...extra,
  };
}
