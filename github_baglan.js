// github_baglan.js
(function () {
  'use strict';

  function showMessage(text, isError) {
    var el = document.getElementById('baglan-mesaj');
    if (!el) return;
    el.innerText = text;
    el.className = isError ? 'baglan-mesaj hata' : 'baglan-mesaj ok';
  }

  function showError(text) {
    showMessage(text, true);
  }

  function showOk(text) {
    showMessage(text, false);
  }

  function isValidRepo(repo) {
    var parts = repo.split('/');
    if (parts.length !== 2) return false;
    if (!parts[0] || !parts[1]) return false;
    if (/\s/.test(repo)) return false;
    return true;
  }

  function isValidYamlContent(text) {
    var lines = text.split('\n');
    for (var i = 0; i < lines.length; i++) {
      if (/^\s*[A-Za-z_][A-Za-z0-9_]*\s*:/.test(lines[i])) {
        return true;
      }
    }
    return false;
  }

  function decodeBase64(content) {
    var binary = atob(content);
    var bytes = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    return new TextDecoder('utf-8').decode(bytes);
  }

  function fetchJson(url, options) {
    return fetch(url, options).then(function (response) {
      return response.text().then(function (text) {
        var data;
        try {
          data = JSON.parse(text);
        } catch (e) {
          data = { message: 'Invalid JSON' };
        }
        return { status: response.status, data: data };
      });
    }).catch(function (err) {
      return { networkError: true };
    });
  }

  function httpError(code) {
    return { code: code };
  }

  function checkToken(token) {
    return fetchJson('https://api.github.com/user', {
      headers: {
        'Authorization': 'Bearer ' + token,
        'Accept': 'application/vnd.github+json'
      }
    }).then(function (result) {
      if (result.networkError) throw httpError('network');
      if (result.status !== 200) throw httpError('token');
      return result.data;
    });
  }

  function checkRepo(repo) {
    return fetchJson('https://api.github.com/repos/' + repo).then(function (result) {
      if (result.networkError) throw httpError('network');
      if (result.status !== 200) throw httpError('repo');
      return result.data;
    });
  }

  function checkYaml(repo, yaml) {
    return fetchJson('https://api.github.com/repos/' + repo + '/contents/' + yaml).then(function (result) {
      if (result.networkError) throw httpError('network');
      if (result.status !== 200) throw httpError('yaml-missing');
      var data = result.data;
      if (!data.content || data.encoding !== 'base64') throw httpError('yaml-missing');
      var text;
      try {
        text = decodeBase64(data.content);
      } catch (e) {
        throw httpError('yaml-missing');
      }
      if (!isValidYamlContent(text)) throw httpError('yaml-invalid');
      return text;
    });
  }

  function validate() {
    var repo = document.getElementById('repo').value.trim();
    var yaml = document.getElementById('yaml').value.trim();
    var token = document.getElementById('token').value.trim();
    if (!repo || !yaml || !token) {
      showError('Lütfen repo, yaml ve token doldurun.');
      return null;
    }
    if (!isValidRepo(repo)) {
      showError("Repo biçimi hatalı: owner/name biçiminde olmalı.");
      return null;
    }
    return { repo: repo, yaml: yaml, token: token };
  }

  function run() {
    var input = validate();
    if (!input) return;
    checkToken(input.token)
      .then(function () {
        return checkRepo(input.repo);
      })
      .then(function () {
        return checkYaml(input.repo, input.yaml);
      })
      .then(function () {
        showOk('Bağlandı: ' + input.repo);
      })
      .catch(function (err) {
        if (err && err.code) {
          if (err.code === 'token') {
            showError('Token doğrulaması başarısız (401).');
          } else if (err.code === 'repo') {
            showError('Repo bulunamadı: ' + input.repo + '.');
          } else if (err.code === 'yaml-missing') {
            showError('Yaml dosyası bulunamadı: ' + input.yaml + '.');
          } else if (err.code === 'yaml-invalid') {
            showError('Yaml içeriği geçersiz.');
          } else if (err.code === 'network') {
            showError("GitHub API'ye ulaşılamadı.");
          } else {
            showError('Beklenmeyen hata.');
          }
        } else {
          showError('Beklenmeyen hata.');
        }
      });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var form = document.getElementById('projeye-baglan-form');
    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        run();
      });
    }
  });
})();
