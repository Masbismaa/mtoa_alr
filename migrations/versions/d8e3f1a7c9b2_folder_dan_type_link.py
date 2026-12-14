"""Kategori jadi Folder + Type link; Public/Private diganti folder Public

Revision ID: d8e3f1a7c9b2
Revises: e1f4a8c2b6d9
Create Date: 2026-12-08 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "d8e3f1a7c9b2"
down_revision = "e1f4a8c2b6d9"
branch_labels = None
depends_on = None

OLD_ROOT_NAME_LIST = ["Web", "Application", "Network", "General"]
PUBLIC_FOLDER_NAME = "Public"
MAX_NAME_LENGTH = 50
ACCESS_FIELD_SET = {"username", "access_note"}
# (field yg boleh, field wajib) per type, urutan = prioritas pas nebak type link di kategori bikinan user
TYPE_RULE_LIST = [
    ("Web", {"url"} | ACCESS_FIELD_SET, {"url"}),
    ("Application", {"url", "address"} | ACCESS_FIELD_SET, set()),
    ("Network", {"address", "port"} | ACCESS_FIELD_SET, {"address"}),
    ("General", set(), set()),
]


def pick_type(row):
    """Type pertama yg muat semua isian link ini (biar ga ada data yg kebuang pas diedit nanti)."""
    filled_set = {name for name in ("url", "address", "port", "username", "access_note") if row[name] not in (None, "")}
    for type_name, allowed_set, required_set in TYPE_RULE_LIST:
        if filled_set <= allowed_set and required_set <= filled_set:
            return type_name
    return None


def upgrade():
    connection = op.get_bind()
    run = lambda sql, **param: connection.execute(sa.text(sql), param)

    # kategori utama bawaan lama (Web, Application, Network, General)
    old_root_id_list = connection.execute(
        sa.text("SELECT id FROM categories WHERE parent_id IS NULL AND user_id IS NULL AND name IN :name_list")
        .bindparams(sa.bindparam("name_list", expanding=True)), {"name_list": OLD_ROOT_NAME_LIST},
    ).scalars().all()

    # 1. Type = nama kategori utama lama
    op.add_column("access_entries", sa.Column("entry_type", sa.String(length=20), nullable=True))
    connection.execute(sa.text("""
        WITH RECURSIVE path AS (
            SELECT id, id AS root_id FROM categories WHERE parent_id IS NULL
            UNION ALL
            SELECT child.id, path.root_id FROM categories child JOIN path ON child.parent_id = path.id
        )
        UPDATE access_entries entry SET entry_type = root.name
        FROM path JOIN categories root ON root.id = path.root_id
        WHERE entry.category_id = path.id AND root.id IN :root_id_list
    """).bindparams(sa.bindparam("root_id_list", expanding=True)), {"root_id_list": old_root_id_list})
    # link di kategori utama bikinan user: tebak dari isiannya
    unfit_id_list = []
    for row in run("SELECT id, url, address, port, username, access_note FROM access_entries WHERE entry_type IS NULL").mappings().all():
        type_name = pick_type(row)
        if type_name is None:
            unfit_id_list.append(row["id"])
        else:
            run("UPDATE access_entries SET entry_type = :type_name WHERE id = :entry_id", type_name=type_name, entry_id=row["id"])
    if unfit_id_list:
        raise RuntimeError(f"Link id {unfit_id_list} ga muat di type mana pun (misal URL + Port). Rapihin isiannya dulu, baru migrasi lagi")
    with op.batch_alter_table("access_entries", schema=None) as batch_op:
        batch_op.alter_column("entry_type", existing_type=sa.String(length=20), nullable=False)
        batch_op.alter_column("category_id", existing_type=sa.Integer(), nullable=True)
        batch_op.create_check_constraint("entry_type_valid", "entry_type IN ('Web', 'Application', 'Network', 'General')")

    # 2. folder Public bersama
    public_id = run("SELECT id FROM categories WHERE parent_id IS NULL AND user_id IS NULL AND name = :name",
                    name=PUBLIC_FOLDER_NAME).scalar()
    if public_id is None:
        public_id = run("""
            INSERT INTO categories (name, description, is_active, created_at, updated_at)
            VALUES (:name, 'Links here can be viewed by every account. Only admins can add links', true, now(), now())
            RETURNING id
        """, name=PUBLIC_FOLDER_NAME).scalar()

    # 3. link Public -> folder Public, link Private di kategori utama lama -> tanpa folder
    run("UPDATE access_entries SET category_id = :public_id WHERE visibility = 'public'", public_id=public_id)
    for old_root_id in old_root_id_list:
        run("UPDATE access_entries SET category_id = NULL WHERE category_id = :root_id", root_id=old_root_id)

    # 4. sub-kategori langsung di bawah kategori lama naik jadi folder utama pemiliknya (nama kembar dikasih nama induk)
    for child in connection.execute(sa.text("""
        SELECT child.id, child.name, child.user_id, parent.name AS parent_name FROM categories child
        JOIN categories parent ON parent.id = child.parent_id
        WHERE parent.id IN :root_id_list ORDER BY child.id
    """).bindparams(sa.bindparam("root_id_list", expanding=True)), {"root_id_list": old_root_id_list}).mappings().all():
        new_name = child["name"]
        for candidate in (child["name"], f"{child['name']} ({child['parent_name']})", f"{child['name']} {child['id']}"):
            is_taken = run("""
                SELECT 1 FROM categories WHERE parent_id IS NULL AND coalesce(user_id, 0) = coalesce(:user_id, 0)
                AND lower(name) = lower(:name)
            """, user_id=child["user_id"], name=candidate[:MAX_NAME_LENGTH]).first() is not None
            # nama "Public" dicadangin buat folder Public bersama biar ga ada dua folder Public di layar user
            if not is_taken and candidate.lower() != PUBLIC_FOLDER_NAME.lower():
                new_name = candidate[:MAX_NAME_LENGTH]
                break
        run("UPDATE categories SET parent_id = NULL, name = :name WHERE id = :category_id", name=new_name, category_id=child["id"])

    # 5. kategori utama lama udah kosong -> hapus
    for old_root_id in old_root_id_list:
        run("DELETE FROM categories WHERE id = :root_id", root_id=old_root_id)


def downgrade():
    """Balikin skema: 4 kategori lama dibikin lagi, link tanpa folder masuk kategori sesuai type-nya.
    Folder hasil naik level & folder Public tetap ada (ga ada data yg dibuang); susunan persis lama cuma dari backup."""
    connection = op.get_bind()
    run = lambda sql, **param: connection.execute(sa.text(sql), param)
    for type_name in OLD_ROOT_NAME_LIST:
        root_id = run("SELECT id FROM categories WHERE parent_id IS NULL AND user_id IS NULL AND name = :name", name=type_name).scalar()
        if root_id is None:
            root_id = run("""
                INSERT INTO categories (name, description, is_active, created_at, updated_at)
                VALUES (:name, '', true, now(), now()) RETURNING id
            """, name=type_name).scalar()
        run("UPDATE access_entries SET category_id = :root_id WHERE category_id IS NULL AND entry_type = :type_name",
            root_id=root_id, type_name=type_name)
    with op.batch_alter_table("access_entries", schema=None) as batch_op:
        batch_op.drop_constraint("entry_type_valid", type_="check")
        batch_op.alter_column("category_id", existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column("entry_type")
