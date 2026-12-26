/**
 * AMFI daily database upload endpoint.
 *
 * Deploy as a Web App:
 *   Execute as: Me
 *   Who has access: Anyone
 *
 * Set Script Properties:
 *   AMFI_FOLDER_ID = 1Kz4nYfFFMxIhOqIir8uaUlxSfSnZ6ju3
 *   AMFI_UPLOAD_TOKEN = a long random secret
 *
 * POST JSON:
 *   { "action":"upload", "token":"...", "filename":"mf.db",
 *     "contentBase64":"..." }
 *
 * The replacement file is created and verified by size before older
 * files with the same name are moved to trash.
 */
function doPost(e) {
  try {
    const props = PropertiesService.getScriptProperties();
    const expectedToken = props.getProperty('AMFI_UPLOAD_TOKEN');
    const folderId = props.getProperty('AMFI_FOLDER_ID');

    if (!expectedToken || !folderId) {
      return json_({ ok: false, error: 'Apps Script setup is incomplete.' });
    }

    const body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (body.action !== 'upload') {
      return json_({ ok: false, error: 'Unsupported action.' });
    }
    if (!body.token || body.token !== expectedToken) {
      return json_({ ok: false, error: 'Unauthorized.' });
    }
    if (body.filename !== 'mf.db' || !body.contentBase64) {
      return json_({ ok: false, error: 'Expected filename mf.db and database content.' });
    }

    const bytes = Utilities.base64Decode(body.contentBase64);
    if (!bytes || bytes.length < 100) {
      return json_({ ok: false, error: 'Uploaded database is empty or too small.' });
    }

    const folder = DriveApp.getFolderById(folderId);
    const blob = Utilities.newBlob(bytes, 'application/x-sqlite3', 'mf.db');
    const newFile = folder.createFile(blob);

    if (newFile.getSize() !== bytes.length) {
      newFile.setTrashed(true);
      return json_({ ok: false, error: 'Drive size verification failed.' });
    }

    // Keep the newly uploaded file safe before retiring any previous copy.
    const oldFiles = folder.getFilesByName('mf.db');
    while (oldFiles.hasNext()) {
      const oldFile = oldFiles.next();
      if (oldFile.getId() !== newFile.getId()) {
        oldFile.setTrashed(true);
      }
    }

    return json_({
      ok: true,
      filename: newFile.getName(),
      fileId: newFile.getId(),
      sizeBytes: newFile.getSize()
    });
  } catch (err) {
    return json_({ ok: false, error: String(err && err.message ? err.message : err) });
  }
}

function json_(value) {
  return ContentService
    .createTextOutput(JSON.stringify(value))
    .setMimeType(ContentService.MimeType.JSON);
}

/** Run once from the Apps Script editor to verify folder access. */
function testDriveAccess() {
  const folderId = PropertiesService.getScriptProperties().getProperty('AMFI_FOLDER_ID');
  if (!folderId) throw new Error('Set AMFI_FOLDER_ID in Script Properties first.');
  const folder = DriveApp.getFolderById(folderId);
  Logger.log('AMFI Drive folder accessible: ' + folder.getName());
}
