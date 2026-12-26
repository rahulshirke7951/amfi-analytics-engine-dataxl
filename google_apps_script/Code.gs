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
 * The first upload creates mf.db. Later uploads replace its binary contents
 * using the Drive API, keeping the same file ID for the analytics engine.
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
    if (!body.token || body.token !== expectedToken) {
      return json_({ ok: false, error: 'Unauthorized.' });
    }

    // Secure download for the analytics engine. The daily database remains
    // private in Drive; only callers with the shared token can retrieve it.
    if (body.action === 'download') {
      const dailyFileId = props.getProperty('AMFI_DAILY_DB_FILE_ID');
      if (!dailyFileId) {
        return json_({ ok: false, error: 'Daily database has not been uploaded yet.' });
      }
      const dailyFile = DriveApp.getFileById(dailyFileId);
      if (dailyFile.getName() !== 'mf.db') {
        return json_({ ok: false, error: 'Configured daily database file is not mf.db.' });
      }
      const dailyBytes = dailyFile.getBlob().getBytes();
      return json_({
        ok: true,
        filename: 'mf.db',
        fileId: dailyFileId,
        sizeBytes: dailyBytes.length,
        contentBase64: Utilities.base64Encode(dailyBytes)
      });
    }

    if (body.action !== 'upload') {
      return json_({ ok: false, error: 'Unsupported action.' });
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

    if (!fileId) {
      // Reuse an existing mf.db if one is already present in the target folder.
      const matches = folder.getFilesByName('mf.db');
      if (matches.hasNext()) {
        file = matches.next();
        fileId = file.getId();
      } else {
        file = folder.createFile(
          Utilities.newBlob(bytes, 'application/x-sqlite3', 'mf.db')
        );
        fileId = file.getId();
      }
      props.setProperty('AMFI_DAILY_DB_FILE_ID', fileId);
    } else {
      file = DriveApp.getFileById(fileId);
    }

    // Replace binary contents while preserving the file ID.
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

/**
 * Run once from the Apps Script editor after updating the code.
 * This verifies both Drive folder access and the Drive API permission used
 * to replace the binary database while preserving its file ID.
 */
function testDriveAccess() {
  const folderId = PropertiesService.getScriptProperties().getProperty('AMFI_FOLDER_ID');
  if (!folderId) throw new Error('Set AMFI_FOLDER_ID in Script Properties first.');

  const folder = DriveApp.getFolderById(folderId);
  Logger.log('AMFI Drive folder accessible: ' + folder.getName());

  const url = 'https://www.googleapis.com/drive/v3/files/' +
    encodeURIComponent(folderId) + '?fields=id,name,mimeType';
  const response = UrlFetchApp.fetch(url, {
    method: 'get',
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true
  });
  if (response.getResponseCode() !== 200) {
    throw new Error('Drive API permission check failed (' +
      response.getResponseCode() + '): ' + response.getContentText());
  }
  Logger.log('Drive API access verified: ' + response.getContentText());
}
