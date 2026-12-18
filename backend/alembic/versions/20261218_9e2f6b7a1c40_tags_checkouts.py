"""tags and check-outs

Revision ID: 9e2f6b7a1c40
Revises: 4b1d8e2a6c93
Create Date: 2026-12-18 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '9e2f6b7a1c40'
down_revision: Union[str, Sequence[str], None] = '4b1d8e2a6c93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('tags',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=64), nullable=False),
    sa.Column('color', sa.String(length=16), server_default='gray', nullable=False),
    sa.Column('checkoutable', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.create_table('item_tags',
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('tag_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tag_id'], ['tags.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('item_id', 'tag_id')
    )
    op.create_index(op.f('ix_item_tags_tag_id'), 'item_tags', ['tag_id'], unique=False)
    op.create_table('checkouts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('quantity', sa.Integer(), server_default='1', nullable=False),
    sa.Column('destination', sa.String(length=255), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('checked_out_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('checked_in_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('checked_in_by_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('quantity >= 1', name='checkout_quantity_positive'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['checked_in_by_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_checkouts_item_id'), 'checkouts', ['item_id'], unique=False)
    op.create_index(op.f('ix_checkouts_checked_in_at'), 'checkouts', ['checked_in_at'], unique=False)
    # Starter tag; rename, recolor or delete it on the Locations & tags page.
    op.execute("INSERT INTO tags (name, color, checkoutable) VALUES ('Tool', 'orange', true)")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_checkouts_checked_in_at'), table_name='checkouts')
    op.drop_index(op.f('ix_checkouts_item_id'), table_name='checkouts')
    op.drop_table('checkouts')
    op.drop_index(op.f('ix_item_tags_tag_id'), table_name='item_tags')
    op.drop_table('item_tags')
    op.drop_table('tags')
