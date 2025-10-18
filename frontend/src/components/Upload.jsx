// src/components/Upload.jsx
import React, { useState } from 'react';

export default function Upload({ defaultTableName = 'uploaded_tables' }) {
  const [file, setFile] = useState(null);
  const [tableName, setTableName] = useState(defaultTableName);
  const [msg, setMsg] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!file) return setMsg('Select a file first, bro.');

    setLoading(true);
    const form = new FormData();
    form.append('file', file);
    form.append('tableName', tableName);

    try {
      const res = await fetch('http://localhost:8000/api/upload-table', {
        method: 'POST',
        body: form,
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Upload failed');
      setMsg(data.message || 'Upload successful!');
    } catch (err) {
      console.error(err);
      setMsg('Error: ' + err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ maxWidth: '600px', margin: '40px auto', padding: '20px' }}>
      <h2>📤 Upload Table (CSV / Excel)</h2>
      <form onSubmit={handleSubmit}>
        <label>
          Table Name:{' '}
          <input
            type="text"
            value={tableName}
            onChange={(e) => setTableName(e.target.value)}
            style={{ padding: '6px', marginBottom: '10px' }}
          />
        </label>
        <br />
        <input
          type="file"
          accept=".csv,.xls,.xlsx"
          onChange={(e) => setFile(e.target.files[0])}
          style={{ marginBottom: '10px' }}
        />
        <br />
        <button type="submit" disabled={loading}>
          {loading ? 'Uploading...' : 'Upload'}
        </button>
      </form>
      {msg && <p style={{ marginTop: '10px' }}>{msg}</p>}
    </div>
  );
}
