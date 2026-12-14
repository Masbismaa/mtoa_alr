// toolbar ikon + tulisan ala ALV SAP di atas tabel: Details | Sort naik/turun | Filter | Export, Layout (kolom) | pindah folder, hapus banyak.
// Sort pake kolom yg lagi dipilih (klik sel / judul kolom), Details buka baris yg lagi aktif.
import Icon from "../shared/Icon.jsx";

function ToolButton({ icon, label, title, isDisabled = false, isPressed, onClick }) {
  return (
    <button
      type="button"
      className="btn alv-tool"
      title={title || label}
      disabled={isDisabled}
      aria-pressed={isPressed}
      onClick={onClick}
    >
      <Icon name={icon} />
      <span>{label}</span>
    </button>
  );
}

export default function AlvToolbar({
  activeRow,
  onOpenRow,
  sortColumn,
  onSort,
  isFilterShown,
  onToggleFilter,
  onApplyFilters,
  hasFilter,
  exportUrl,
  columnMenu,
  moveFolder,
  bulkDelete,
  countText,
}) {
  const sortTitle = sortColumn ? ` by ${sortColumn.label}` : " (click a column first)";
  return (
    <div className="alv-toolbar" role="toolbar" aria-label="List toolbar">
      <ToolButton
        icon="eye"
        label="Details"
        title={activeRow ? `Details: ${activeRow.title} (Enter)` : "Details (select a row first)"}
        isDisabled={!activeRow}
        onClick={() => onOpenRow(activeRow)}
      />
      <span className="alv-divider" aria-hidden="true" />
      <ToolButton icon="arrow_up" label="Sort ascending" title={"Sort ascending" + sortTitle} isDisabled={!sortColumn} onClick={() => onSort(sortColumn.key)} />
      <ToolButton icon="arrow_down" label="Sort descending" title={"Sort descending" + sortTitle} isDisabled={!sortColumn} onClick={() => onSort("-" + sortColumn.key)} />
      {hasFilter && (
        <>
          <span className="alv-divider" aria-hidden="true" />
          <ToolButton icon="filter" label="Filter" title="Show / hide the filter row" isPressed={isFilterShown} onClick={onToggleFilter} />
          <ToolButton icon="filter_check" label="Apply filter" title="Apply the column filters" isDisabled={!isFilterShown} onClick={onApplyFilters} />
        </>
      )}
      <span className="alv-divider" aria-hidden="true" />
      {exportUrl && (
        <a href={exportUrl} className="btn alv-tool" title="Export the list to Excel">
          <Icon name="file_spreadsheet" />
          <span>Export Excel</span>
        </a>
      )}
      {columnMenu}
      {moveFolder}
      {bulkDelete}
      {countText && <span className="alv-count">{countText}</span>}
    </div>
  );
}
