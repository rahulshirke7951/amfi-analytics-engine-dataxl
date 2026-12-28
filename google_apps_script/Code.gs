/**
 * AMFI Google Drive file service.
 *
 * Supports authenticated upload/download for:
 *   - mf.db
 *   - dashboard_data.xlsx
 *
 * Deploy as a Web App:
 *   Execute as: Me
 *   Who has access: Anyone
 *
 * Required Script Properties:
 *   AMFI_FOLDER_ID
 *   AMFI_UPLOAD_TOKEN
 *
 * File ID properties are created automatically:
 *   AMFI_DAILY_DB_FILE_ID
 *   AMFI_DASHBOARD_XLSX_FILE_ID
 *
 * POST JSON:
 *   { action: "upload"|"download", token: "...", filename: "mf.db"|"dashboard_data.xlsx" }
 *   Upload additionally requires contentBase64.
 */
const FILES_ = {
  "mf.db": {
    idProperty: "AMFI_DAILY_DB_FILE_ID",
    mimeType: "application/x-sqlite3",
    minBytes: 100
  },
  "dashboard_data.xlsx": {
    idProperty: "AMFI_DASHBOARD_XLSX_FILE_ID",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    minBytes: 100
  }
};

function doPost(e) {
  try {
    const props = PropertiesService.getScriptProperties();
    const expectedToken = props.getProperty("AMFI_UPLOAD_TOKEN");
    const folderId = props.getProperty("AMFI_FOLDER_ID");

    if (!expectedToken || !folderId) {
      return json_({ ok: false, error: "Apps Script setup is incomplete." });
    }

    const body = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    if (!body.token || body.token !== expectedToken) {
      return json_({ ok: false, error: "Unauthorized." });
    }

    const filename = String(body.filename || "");
    const config = FILES_[filename];
    if (!config) {
      return json_({ ok: false, error: "Unsupported filename." });
    }

    if (body.action === "download") {
      let fileId = props.getProperty(config.idProperty);
      let file = null;

      // Recover the ID for files already present in the configured folder.
      // This avoids requiring a fresh upload just to initialise the ID property.
      if (fileId) {
        try {
          file = DriveApp.getFileById(fileId);
          if (file.getName() !== filename) file = null;
        } catch (lookupError) {
          file = null;
        }
      }

      if (!file) {
        const folder = DriveApp.getFolderById(folderId);
        const matches = folder.getFilesByName(filename);
        if (!matches.hasNext()) {
          return json_({ ok: false, error: filename + " has not been uploaded yet." });
        }
        file = matches.next();
        fileId = file.getId();
        props.setProperty(config.idProperty, fileId);
      }

      const bytes = file.getBlob().getBytes();
      if (bytes.length < config.minBytes) {
        return json_({ ok: false, error: "Stored file is unexpectedly small." });
      }
      return json_({
        ok: true,
        filename: filename,
        fileId: fileId,
        sizeBytes: bytes.length,
        contentBase64: Utilities.base64Encode(bytes)
      });
    }

    if (body.action !== "upload" || !body.contentBase64) {
      return json_({ ok: false, error: "Upload requires contentBase64." });
    }

    const bytes = Utilities.base64Decode(body.contentBase64);
    if (!bytes || bytes.length < config.minBytes) {
      return json_({ ok: false, error: "Uploaded file is empty or unexpectedly small." });
    }

    const folder = DriveApp.getFolderById(folderId);
    let fileId = props.getProperty(config.idProperty);
    let file;

    if (!fileId) {
      const matches = folder.getFilesByName(filename);
      if (matches.hasNext()) {
        file = matches.next();
        fileId = file.getId();
      } else {
        file = folder.createFile(Utilities.newBlob(bytes, config.mimeType, filename));
        fileId = file.getId();
      }
      props.setProperty(config.idProperty, fileId);
    }

    const url = "https://www.googleapis.com/upload/drive/v3/files/" +
      encodeURIComponent(fileId) + "?uploadType=media";
    const response = UrlFetchApp.fetch(url, {
      method: "patch",
      contentType: config.mimeType,
      payload: bytes,
      headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
      muteHttpExceptions: true
    });
    const status = response.getResponseCode();
    if (status < 200 || status >= 300) {
      throw new Error("Drive update failed (" + status + "): " + response.getContentText());
    }

    file = DriveApp.getFileById(fileId);
    if (file.getName() !== filename || file.getSize() !== bytes.length) {
      throw new Error("Drive verification failed for " + filename + ".");
    }

    return json_({
      ok: true,
      filename: filename,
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
 * Run once from the Apps Script editor to verify the configured Drive folder.
 */
function testDriveAccess() {
  const folderId = PropertiesService.getScriptProperties().getProperty("AMFI_FOLDER_ID");
  if (!folderId) throw new Error("Set AMFI_FOLDER_ID in Script Properties first.");
  const folder = DriveApp.getFolderById(folderId);
  Logger.log("AMFI Drive folder accessible: " + folder.getName());

  const url = "https://www.googleapis.com/drive/v3/files/" +
    encodeURIComponent(folderId) + "?fields=id,name,mimeType";
  const response = UrlFetchApp.fetch(url, {
    method: "get",
    headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true
  });
  if (response.getResponseCode() !== 200) {
    throw new Error("Drive API permission check failed (" +
      response.getResponseCode() + "): " + response.getContentText());
  }
  Logger.log("Drive API access verified: " + response.getContentText());
}
