"""Store MovieLens cold-start counts separately from community activity."""
from alembic import op
import sqlalchemy as sa

revision = '72cac3f705af'
down_revision = '4d343552c7bd'
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table('movielens_popularity'):
        op.create_table('movielens_popularity',
                        sa.Column('movie_id', sa.String(20), primary_key=True),
                        sa.Column('likes', sa.Integer(), nullable=False))
        op.create_index('ix_movielens_popularity_likes', 'movielens_popularity', ['likes'])


def downgrade():
    op.drop_table('movielens_popularity')
