/**
 * AMFI daily database upload endpoint.
 *
 * Deploy as a Web App:
 *   Execute as: Me
 *   Who has access: Anyone
 *
 * Script Properties:
 *   AMFI_FOLDER_ID = 1Kz4nYfFFMxIhOqIir8uaUlxSfSnZ6ju3
 *   AMFI_UPLOAD_TOKEN = the same long random secret already created
 *   AMFI_DAILY_DB_FILE_ID = created automatically after the first upload
 *
 * POST JSON:
 *   { "action":"upload", "token":"...", "filename":"mf.db",
 *     "contentBase64":"..." }
 *
 * The first upload creates mf.db. Later uploads replace the contents of
 * that same Drive file, so its file ID remains stable for the analytics engine.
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
    let fileId = props.getProperty('AMFI_DAILY_DB_FILE_ID');
    let file;

    if (fileId) {
      // Replace binary contents using the Drive API; this preserves the file ID.
      const url = 'https://www.googleapis.com/upload/drive/v3/files/' +
        encodeURIComponent(fileId) + '?uploadType=media';
      const response = UrlFetchApp.fetch(url, {
        method: 'patch',
        contentType: 'application/x-sqlite3',
        payload: bytes,
        headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
        muteHttpExceptions: true
      });
      const status = response.getResponseCode();
      if (status < 200 || status >= 300) {
        throw new Error('Drive update failed (' + status + '): ' + response.getContentText());
      }
      file = DriveApp.getFileById(fileId);
    } else {
      // Reuse an existing mf.db in the target folder if one is already present.
      const matches = folder.getFilesByName('mf.db');
      if (matches.hasNext()) {
        file = matches.next();
        fileId = file.getId();
        const url = 'https://www.googleapis.com/upload/drive/v3/files/' +
          encodeURIComponent(fileId) + '?uploadType=media';
        const response = UrlFetchApp.fetch(url, {
          method: 'patch',
          contentType: 'application/x-sqlite3',
          payload: bytes,
          headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
          muteHttpExceptions: true
        });
        const status = response.getResponseCode();
        if (status < 200 || status >= 300) {
          throw new Error('Drive update failed (' + status + '): ' + response.getContentText());
        }
      } else {
        const blob = Utilities.newBlob(bytes, 'application/x-sqlite3', 'mf.db');
        file = folder.createFile(blob);
        fileId = file.getId();
      }
      props.setProperty('AMFI_DAILY_DB_FILE_ID', fileId);
    }

    file = DriveApp.getFileById(fileId);
    if (file.getSize() !== bytes.length) {
      throw new Error('Drive size verification failed. Expected ' + bytes.length +
        ' bytes but found ' + file.getSize() + '.');
    }

    return json_({
      ok: true,
      filename: file.getName(),
      fileId: fileId,
      sizeBytes: file.getSize()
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
