// tabel link ala ALV (Daftar Link & isi kategori). Isi kartu #daftar_link: judul, toolbar ALV, tabel, navigasi halaman.
//
// Alur data:
//   payload awal (ditempel server di data-entry-table) -> tampil
//   user ngurutin / filter kolom / pindah halaman -> load(kriteria, halaman) -> API -> payload baru -> tampil
// Semua yg nentuin ISI tabel (filter, hak akses, label, URL) ada di server: app/services/entry_table_service.py
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Icon from "../shared/Icon.jsx";
import { postJson } from "../shared/api.js";
import { copyText } from "../shared/clipboard.js";
import { isInteractiveTarget } from "../shared/events.js";
import { navigateTo, reloadPage } from "../shared/navigation.js";
import { buildUrl, withQueryValue } from "../shared/queryString.js";
import { showStatus } from "../shared/statusBar.js";
import AlvToolbar from "./AlvToolbar.jsx";
import ColumnMenu from "./ColumnMenu.jsx";
import EmptyState from "./EmptyState.jsx";
import ExportMenu from "./ExportMenu.jsx";
import MoveFolderDialog from "./MoveFolderDialog.jsx";
import Pagination from "./Pagination.jsx";
import RowContextMenu from "./RowContextMenu.jsx";
import TableHead from "./TableHead.jsx";
import { getColumnRenderer } from "./columns.jsx";
import useActiveRow from "./useActiveRow.js";
import useColumnLayout from "./useColumnLayout.js";
import useTableData, { HISTORY_NONE } from "./useTableData.js";

const COPY_PREVIEW_LENGTH = 60;
const FILTER_SHOWN_KEY = "alr_alv_filter_shown";

// baris filter ditampilin / disembunyiin lewat toolbar ALV, pilihannya diinget di browser ini
function readFilterShown() {
  try {
    return localStorage.getItem(FILTER_SHOWN_KEY) !== "0";
  } catch (error) {
    return true;
  }
}

async function copyWithStatus(text) {
  try {
    await copyText(text);
    const preview = text.length > COPY_PREVIEW_LENGTH ? text.slice(0, COPY_PREVIEW_LENGTH) + "…" : text;
    showStatus("Copied: " + preview, "success", false);
  } catch (error) {
    showStatus("Copy failed; the browser did not allow it", "danger");
  }
}

function openRow(row) {
  navigateTo(row.detail_url);
}

export default function EntryTable({ initialPayload }) {
  const { payload, isLoading, error, load } = useTableData(initialPayload);
  const layout = useColumnLayout({
    tableKey: initialPayload.table_key,
    layoutUrl: initialPayload.layout_url,
    initialLayout: initialPayload.layout,
    defaultLayout: initialPayload.default_layout,
    defaultWidthDict: initialPayload.default_width_dict,
  });
  const { activeIndex, activate } = useActiveRow(payload.rows);
  const [isResizing, setIsResizing] = useState(false);
  // menu klik kanan yg lagi kebuka: { rowIndex, columnKey, x, y }
  const [menu, setMenu] = useState(null);
  const menuRowIndexRef = useRef(null);
  const headingRef = useRef(null);
  const rowElList = useRef([]);
  // id baris yg dicentang (buat pindah folder & hapus banyak). Isi tabel ganti -> centangan dikosongin
  const [selectedIdSet, setSelectedIdSet] = useState(() => new Set());
  const isBulkDelete = Boolean(payload.bulk_delete_url);
  const isMoveFolder = Boolean(payload.move_folder_url);
  const isSelectable = isBulkDelete || isMoveFolder;
  const canSelectRow = (row) => (isBulkDelete && row.can_delete) || (isMoveFolder && row.can_move);
  const selectableIdList = payload.rows.filter(canSelectRow).map((row) => row.id);
  const pickSelectedIdList = (key) => payload.rows.filter((row) => row[key] && selectedIdSet.has(row.id)).map((row) => row.id);
  const deleteIdList = pickSelectedIdList("can_delete");
  const moveIdList = pickSelectedIdList("can_move");
  // dialog Change folder yg lagi kebuka: { idList }
  const [moveDialog, setMoveDialog] = useState(null);
  useEffect(() => { setSelectedIdSet(new Set()); }, [payload.rows]);
  // kolom yg lagi dipilih (klik sel / judul kolom) -> dipake tombol Sort di toolbar ALV
  const [selectedColumnKey, setSelectedColumnKey] = useState(null);
  const [isFilterShown, setIsFilterShown] = useState(readFilterShown);
  const applyFiltersRef = useRef(null);

  const visibleColumns = payload.columns.filter((column) => !layout.isHidden(column));
  const buildPageHref = (query, page) => buildUrl(payload.page_url, query, page, payload.anchor);

  // AKSI YG NGAMBIL DATA BARU
  function handleSort(nextSort) {
    setSelectedColumnKey(nextSort.replace(/^-/, ""));
    load({ ...payload.query, sort: [nextSort] }, 1);
  }

  function toggleFilterShown() {
    setIsFilterShown((current) => {
      try { localStorage.setItem(FILTER_SHOWN_KEY, current ? "0" : "1"); } catch (error) {}
      return !current;
    });
  }

  // klik baris: baris jadi aktif, kolom sel yg diklik jadi kolom pilihan
  function handleRowClick(event, index) {
    activate(index);
    const cellEl = event.target.closest("td[data-column]");
    if (cellEl) setSelectedColumnKey(cellEl.dataset.column);
  }

  // changeDict = { key filter: nilai baru }, nilai kosong = filternya dihapus. Halaman balik ke 1
  function handleFilterApply(changeDict) {
    let nextQuery = payload.query;
    Object.entries(changeDict).forEach(([key, value]) => {
      nextQuery = withQueryValue(nextQuery, key, value);
    });
    load(nextQuery, 1);
  }

  // pindah halaman: abis datanya dateng, fokus & layar ke judul tabel (tombol halaman yg diklik bisa aja ilang)
  async function handlePageChange(page) {
    const data = await load(payload.query, page);
    if (!data || !headingRef.current) return;
    headingRef.current.focus({ preventScroll: true });
    if (headingRef.current.getBoundingClientRect().top < 0) headingRef.current.scrollIntoView({ block: "start" });
  }

  // CENTANG BARIS, HAPUS BANYAK, PINDAH FOLDER
  function toggleRowSelection(rowId) {
    setSelectedIdSet((current) => {
      const next = new Set(current);
      if (next.has(rowId)) next.delete(rowId);
      else next.add(rowId);
      return next;
    });
  }

  function toggleAllSelection() {
    const isAllChecked = selectableIdList.length > 0 && selectableIdList.every((rowId) => selectedIdSet.has(rowId));
    setSelectedIdSet(isAllChecked ? new Set() : new Set(selectableIdList));
  }

  async function handleBulkDelete(idList) {
    const message = `${idList.length} selected data will be permanently deleted, including their attachments.`;
    const isConfirmed = window.AlrConfirm
      ? await window.AlrConfirm.open({ title: "Delete selected data?", message, okLabel: "Yes, delete" })
      : window.confirm(message);
    if (!isConfirmed) return;
    try {
      const data = await postJson(payload.bulk_delete_url, { entry_id_list: idList });
      showStatus(`${data.deleted_count} data deleted`, "success");
      load(payload.query, payload.page, HISTORY_NONE);
    } catch (deleteError) {
      showStatus(deleteError.message, "danger");
    }
  }

  async function handleMoveFolder(categoryId) {
    try {
      const data = await postJson(payload.move_folder_url, { entry_id_list: moveDialog.idList, category_id: categoryId });
      const folderLabel = (payload.folder_option_list.find((option) => String(option.id) === String(categoryId)) || {}).label;
      const skippedText = data.skipped_list.length
        ? `; ${data.skipped_list.length} skipped (${data.skipped_list.map((item) => `${item.title}: ${item.reason}`).join("; ")})`
        : "";
      showStatus(`${data.moved_count} data moved to ${folderLabel}${skippedText}`, data.moved_count ? "success" : "warning");
      setMoveDialog(null);
      load(payload.query, payload.page, HISTORY_NONE);
    } catch (moveError) {
      showStatus(moveError.message, "danger");
    }
  }

  // BINTANG FAVORIT: abis disimpen, tabel dimuat ulang (di filter Favorites barisnya langsung ilang)
  async function handleToggleFavorite(row) {
    try {
      const data = await postJson(row.favorite_url, {});
      showStatus(data.is_favorite ? `Added to Favorites: ${row.title}` : `Removed from Favorites: ${row.title}`, "success");
      load(payload.query, payload.page, HISTORY_NONE);
    } catch (favoriteError) {
      showStatus(favoriteError.message, "danger");
    }
  }

  // MENU KLIK KANAN
  // isi tabel ganti -> menu ditutup (nomor barisnya udah nunjuk data lain)
  useEffect(() => {
    menuRowIndexRef.current = null;
    setMenu(null);
  }, [payload.rows]);

  // isRefocus = fokus balik ke baris asal (ditutup lewat keyboard / abis milih)
  const closeMenu = useCallback((isRefocus) => {
    const rowIndex = menuRowIndexRef.current;
    menuRowIndexRef.current = null;
    setMenu(null);
    if (isRefocus && rowIndex !== null && rowElList.current[rowIndex]) rowElList.current[rowIndex].focus();
  }, []);

  function openMenu(nextMenu) {
    menuRowIndexRef.current = nextMenu.rowIndex;
    setMenu(nextMenu);
  }

  function buildMenuItemList(row, columnKey) {
    const itemList = [{ label: "Open", icon: "eye", onSelect: () => openRow(row) }];
    const column = visibleColumns.find((item) => item.key === columnKey);
    if (column) {
      itemList.push({ label: "Copy " + column.label, icon: "copy", onSelect: () => copyWithStatus(getColumnRenderer(column.key).copyValue(row)) });
    }
    itemList.push({
      label: "Copy row",
      icon: "copy",
      onSelect: () => copyWithStatus(visibleColumns.map((item) => getColumnRenderer(item.key).copyValue(row)).join("\t")),
    });
    if (isMoveFolder && row.can_move) {
      itemList.push({ label: "Change folder", icon: "folder_symlink", onSelect: () => setMoveDialog({ idList: [row.id] }) });
    }
    if (isBulkDelete && row.can_delete) {
      itemList.push({ label: "Delete", icon: "trash", onSelect: () => handleBulkDelete([row.id]) });
    }
    return itemList;
  }

  // MOUSE DI BARIS
  function handleRowContextMenu(event, index) {
    // klik kanan di link: menu bawaan browser (buka di tab baru, salin link)
    if (isInteractiveTarget(event.target)) return;
    event.preventDefault();
    activate(index);
    const cellEl = event.target.closest("td");
    openMenu({ rowIndex: index, columnKey: cellEl ? cellEl.dataset.column : null, x: event.clientX, y: event.clientY });
  }

  function setRowElement(index) {
    return (element) => {
      rowElList.current[index] = element;
    };
  }

  const hasRows = payload.rows.length > 0;
  // ga ada data sama sekali -> cukup pesan kosong. Kosong gara-gara filter -> kepala tabel tetep ada biar filternya bisa dihapus
  const isTableShown = hasRows || payload.is_filtered;
  const heading = payload.heading;
  // filter yg lagi kepake tetep keliatan walau barisnya disembunyiin, biar user tau kenapa datanya kesaring
  const hasActiveColumnFilter = payload.columns.some((column) => column.filter && (column.filter.value || column.filter.is_locked));
  const isFilterRowShown = isFilterShown || hasActiveColumnFilter;
  const sortColumn = visibleColumns.find((column) => column.key === selectedColumnKey && column.is_sortable) || null;

  return (
    <>
      <div className="card-header">
        <h3 className="card-title" ref={headingRef} tabIndex={-1} aria-live="polite">
          <Icon name={heading.icon} /> {heading.text}
        </h3>
      </div>

      {isTableShown && (
        <AlvToolbar
          activeRow={payload.rows[activeIndex] || null}
          onOpenRow={openRow}
          sortColumn={sortColumn}
          onSort={handleSort}
          isFilterShown={isFilterRowShown}
          onToggleFilter={toggleFilterShown}
          onApplyFilters={() => { if (applyFiltersRef.current) applyFiltersRef.current(); }}
          hasFilter={visibleColumns.some((column) => column.filter)}
          exportMenu={payload.export_url && (
            <ExportMenu exportUrl={payload.export_url} attachmentUrl={payload.export_attachment_url} />
          )}
          columnMenu={(
            <ColumnMenu
              tableKey={payload.table_key}
              columns={payload.columns}
              isHidden={layout.isHidden}
              onToggle={layout.setHidden}
              onReset={layout.reset}
              saveStatus={layout.saveStatus}
            />
          )}
          moveFolder={isMoveFolder && (
            <button
              type="button"
              className="btn btn-sm btn-ghost-primary alv-move"
              disabled={moveIdList.length === 0}
              title="Move the selected data to another folder (tick the rows first)"
              onClick={() => setMoveDialog({ idList: moveIdList })}
            >
              <Icon name="folder_symlink" /> Change folder{moveIdList.length ? ` (${moveIdList.length})` : ""}
            </button>
          )}
          bulkDelete={isBulkDelete && (
            <button
              type="button"
              className="btn btn-sm btn-ghost-danger alv-delete"
              disabled={deleteIdList.length === 0}
              title="Delete the selected data (tick the rows first)"
              onClick={() => handleBulkDelete(deleteIdList)}
            >
              <Icon name="trash" /> Delete{deleteIdList.length ? ` (${deleteIdList.length})` : ""}
            </button>
          )}
          countText={heading.count_text}
        />
      )}

      {error && (
        <div className="alert alert-danger m-3" role="alert">
          <Icon name="alert_triangle" /> {error.message}
          {error.isSessionExpired && (
            <> <button type="button" className="btn btn-sm ms-2" onClick={reloadPage}>Reload</button></>
          )}
        </div>
      )}

      {isTableShown ? (
        <div className="table-responsive">
          <table
            className={"table table-vcenter card-table table-stack data-table" + (isResizing ? " is-resizing" : "")}
            aria-busy={isLoading ? "true" : "false"}
          >
            {/* key baru tiap data ganti -> isian filter kolom balik ke nilai yg dipake server */}
            <TableHead
              key={JSON.stringify(payload.query)}
              columns={visibleColumns}
              getWidth={layout.getWidth}
              onResize={layout.setWidth}
              onResizeStateChange={setIsResizing}
              buildSortHref={(nextSort) => buildPageHref({ ...payload.query, sort: [nextSort] }, 1)}
              onSort={handleSort}
              onFilterApply={handleFilterApply}
              isFilterShown={isFilterRowShown}
              applyFiltersRef={applyFiltersRef}
              selection={isSelectable ? {
                isAllChecked: selectableIdList.length > 0 && selectableIdList.every((rowId) => selectedIdSet.has(rowId)),
                isSomeChecked: selectedIdSet.size > 0 && selectedIdSet.size < selectableIdList.length,
                isDisabled: selectableIdList.length === 0,
                onToggleAll: toggleAllSelection,
              } : null}
            />
            <tbody>
              {payload.rows.map((row, index) => (
                <tr
                  key={row.id}
                  ref={setRowElement(index)}
                  data-row-url={row.detail_url}
                  className={index === activeIndex ? "is-active" : undefined}
                  onClick={(event) => handleRowClick(event, index)}
                  onDoubleClick={(event) => { if (!isInteractiveTarget(event.target)) openRow(row); }}
                  onContextMenu={(event) => handleRowContextMenu(event, index)}
                >
                  {isSelectable && (
                    <td className="cell-select">
                      <input
                        type="checkbox"
                        className="form-check-input m-0"
                        aria-label={`Select ${row.title}`}
                        title={canSelectRow(row) ? undefined : "You can't change this data"}
                        checked={selectedIdSet.has(row.id)}
                        disabled={!canSelectRow(row)}
                        onChange={() => toggleRowSelection(row.id)}
                      />
                    </td>
                  )}
                  {visibleColumns.map((column) => {
                    const renderer = getColumnRenderer(column.key);
                    return (
                      <td
                        key={column.key}
                        data-column={column.key}
                        data-label={column.label}
                        className={[renderer.className, column.key === selectedColumnKey ? "is-column-selected" : ""].filter(Boolean).join(" ") || undefined}
                        title={renderer.title ? renderer.title(row) : undefined}
                      >
                        {renderer.render(row, { onToggleFavorite: handleToggleFavorite })}
                      </td>
                    );
                  })}
                </tr>
              ))}
              {!hasRows && payload.empty && (
                <tr>
                  <td colSpan={visibleColumns.length + (isSelectable ? 1 : 0)}><EmptyState empty={payload.empty} /></td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      ) : (
        payload.empty && <EmptyState empty={payload.empty} />
      )}

      <Pagination
        page={payload.page}
        pages={payload.pages}
        pageList={payload.page_list}
        buildPageHref={(page) => buildPageHref(payload.query, page)}
        onPageChange={handlePageChange}
      />

      {/* menu klik kanan dirender langsung di <body> (portal): kartu punya animasi transform (app-fade-up),
          yg bikin position: fixed di dalemnya dihitung dari kartu, bukan dari layar -> menunya nongol di tempat lain */}
      {menu && payload.rows[menu.rowIndex] && createPortal(
        <RowContextMenu
          x={menu.x}
          y={menu.y}
          itemList={buildMenuItemList(payload.rows[menu.rowIndex], menu.columnKey)}
          onClose={closeMenu}
        />,
        document.body,
      )}

      {moveDialog && createPortal(
        <MoveFolderDialog
          count={moveDialog.idList.length}
          folderOptionList={payload.folder_option_list}
          onConfirm={handleMoveFolder}
          onClose={() => setMoveDialog(null)}
        />,
        document.body,
      )}
    </>
  );
}
