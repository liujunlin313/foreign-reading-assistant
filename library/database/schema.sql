-- Store book versions, their ordered sections and text blocks in the long-book database.

CREATE TABLE IF NOT EXISTS books (
    id integer PRIMARY KEY CHECK (id > 0),
    title text NOT NULL,
    normalized_title text NOT NULL,
    authors text[] NOT NULL,
    normalized_authors text NOT NULL,
    downloads integer NOT NULL DEFAULT 0,
    language text NOT NULL DEFAULT 'en',
    source_url text NOT NULL,
    download_url text NOT NULL,
    license_note text NOT NULL,
    raw_path text NOT NULL,
    current_version text NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS book_versions (
    book_id integer NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    version_id text NOT NULL,
    raw_sha256 text NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (book_id, version_id)
);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'reader_current_version' AND conrelid = 'books'::regclass) THEN
        ALTER TABLE books ADD CONSTRAINT reader_current_version
            FOREIGN KEY (id, current_version) REFERENCES book_versions (book_id, version_id)
            DEFERRABLE INITIALLY DEFERRED;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS sections (
    book_id integer NOT NULL,
    version_id text NOT NULL,
    section_no integer NOT NULL CHECK (section_no >= 0),
    title text,
    block_count integer NOT NULL CHECK (block_count > 0),
    PRIMARY KEY (book_id, version_id, section_no),
    FOREIGN KEY (book_id, version_id) REFERENCES book_versions(book_id, version_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blocks (
    book_id integer NOT NULL,
    version_id text NOT NULL,
    section_no integer NOT NULL,
    block_no integer NOT NULL CHECK (block_no >= 0),
    body text NOT NULL CHECK (body <> ''),
    PRIMARY KEY (book_id, version_id, section_no, block_no),
    FOREIGN KEY (book_id, version_id, section_no)
      REFERENCES sections(book_id, version_id, section_no) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS books_title_idx ON books (normalized_title);

CREATE TABLE IF NOT EXISTS book_difficulty (
    book_id integer NOT NULL,
    version_id text NOT NULL,
    difficulty_level smallint CHECK (difficulty_level BETWEEN 1 AND 5),
    difficulty_detail jsonb NOT NULL,
    PRIMARY KEY (book_id, version_id),
    FOREIGN KEY (book_id, version_id) REFERENCES book_versions(book_id, version_id) ON DELETE CASCADE
);
