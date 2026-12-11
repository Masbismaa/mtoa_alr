// dialog Change folder: pilih folder tujuan buat data yg dicentang / diklik kanan.
// Pake <dialog> + gaya .confirm-dialog yg sama kayak dialog konfirmasi biar tampilannya seragam.
import { useEffect, useRef, useState } from "react";
import Icon from "../shared/Icon.jsx";

export default function MoveFolderDialog({ count, folderOptionList, onConfirm, onClose }) {
  const dialogRef = useRef(null);
  const [categoryId, setCategoryId] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    const dialogEl = dialogRef.current;
    // jsdom (test) belum punya showModal
    if (typeof dialogEl.showModal === "function") dialogEl.showModal();
    else dialogEl.setAttribute("open", "");
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setIsSaving(true);
    await onConfirm(categoryId);
    setIsSaving(false);
  }

  return (
    <dialog
      ref={dialogRef}
      className="confirm-dialog"
      aria-labelledby="move_folder_title"
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === dialogRef.current) onClose(); }}
    >
      <form className="modal-content" onSubmit={handleSubmit}>
        <div className="modal-status bg-primary" />
        <div className="modal-body py-4">
          <div className="text-center">
            <span className="text-primary confirm-dialog-icon"><Icon name="folder_symlink" /></span>
            <h3 id="move_folder_title">Change folder</h3>
            <div className="text-secondary mb-3">Move {count} selected data to the folder you choose.</div>
          </div>
          <label className="form-label" htmlFor="move_folder_select">
            <Icon name="folder" /> Destination folder
          </label>
          <select
            id="move_folder_select"
            className="form-select"
            value={categoryId}
            onChange={(event) => setCategoryId(event.target.value)}
          >
            {folderOptionList.map((option) => (
              <option key={option.id} value={option.id}>{option.label}</option>
            ))}
          </select>
          <div className="form-hint">"No folder" takes the data out of its folder.</div>
        </div>
        <div className="modal-footer">
          <div className="row w-100 g-2">
            <div className="col">
              <button type="button" className="btn w-100" onClick={onClose}>
                <Icon name="close" /> Cancel
              </button>
            </div>
            <div className="col">
              <button type="submit" className="btn btn-primary w-100" disabled={isSaving}>
                <Icon name="folder_symlink" /> {isSaving ? "Moving…" : "Move"}
              </button>
            </div>
          </div>
        </div>
      </form>
    </dialog>
  );
}
