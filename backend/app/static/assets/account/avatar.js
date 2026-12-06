/* 在账号面板选择预设头像或上传图片，成功后刷新当前用户头像。 */
(() => {
  'use strict';
  const names = ['松针', '赤陶', '蓝菱', '紫藤', '麦穗', '青瓷', '蔷薇', '橄榄', '靛蓝', '暖砂'];
  const imageUrl = i => '/assets/account/identicons/' + i + '.png';
  const imageTypes = ['image/png','image/jpeg','image/webp'];

  function image(src) {
    const img = document.createElement('img');
    img.alt = '';
    img.width = img.height = 48;
    img.src = src;
    img.addEventListener('error', () => { img.src = imageUrl(0); }, {once:true});
    return img;
  }

  function badge(button, user) {
    button.classList.toggle('with-avatar', Boolean(user));
    if (!user) {
      button.textContent = '登录 / 注册';
      button.removeAttribute('aria-label');
      button.removeAttribute('title');
      return;
    }
    const label = document.createElement('span');
    label.className = 'account-name';
    label.textContent = user.username;
    button.replaceChildren(image(user.avatar?.url || imageUrl(0)), label);
    button.setAttribute('aria-label', user.username + '，账号设置');
    button.title = user.username + ' · 账号设置';
  }

  function picker(user, saved) {
    const details = document.createElement('details');
    details.className = 'portrait-picker';
    const summary = document.createElement('summary');
    const preview = image(user.avatar?.url || imageUrl(0));
    summary.append(preview, '更换头像');
    const presets = document.createElement('div');
    presets.className = 'portrait-options';
    presets.setAttribute('role', 'group');
    presets.setAttribute('aria-label', '预设头像');
    const status = document.createElement('p');
    status.setAttribute('role','status');
    status.className = 'portrait-status';
    const upload = document.createElement('input');
    upload.type = 'file';
    upload.accept = imageTypes.join(',');
    upload.className = 'sr-only';
    const uploadLabel = document.createElement('label');
    uploadLabel.className = 'portrait-upload';
    uploadLabel.append(upload, '上传图片');
    const help = document.createElement('small');
    help.textContent = 'PNG、JPEG 或 WebP，最大 4 MB';

    function mark() {
      for (const option of presets.children) {
        option.setAttribute('aria-pressed', String(Number(option.dataset.preset) === user.avatar?.preset));
      }
      preview.src = user.avatar?.url || imageUrl(0);
    }
    async function change(path, body, type) {
      if (upload.disabled) return;
      upload.disabled = true;
      for (const item of presets.children) item.disabled = true;
      status.textContent = '正在保存…';
      try {
        const response = await fetch('/api/v1/auth/avatar/' + path, {
          method:'PUT', headers:{'Content-Type':type, 'X-Lingua-User':user.id}, body
        });
        const data = await response.json();
        if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : '头像保存失败');
        saved(data);
        mark();
        status.textContent = '头像已保存';
      } catch (error) {
        status.textContent = error instanceof TypeError ? '暂时连不上服务，请稍后重试' : error.message;
      } finally {
        upload.disabled = false;
        for (const item of presets.children) item.disabled = false;
      }
    }
    names.forEach((name, i) => {
      const option = document.createElement('button');
      option.type = 'button';
      option.dataset.preset = i;
      option.title = name;
      option.setAttribute('aria-label', name + '头像');
      option.append(image(imageUrl(i)));
      option.onclick = () => change('preset', JSON.stringify({preset:i}), 'application/json');
      presets.append(option);
    });
    upload.onchange = () => {
      const file = upload.files[0];
      upload.value = '';
      if (!file) return;
      if (file.size > 4 * 1024 * 1024) {
        status.textContent = '头像最大为 4 MB，请缩小图片再上传';
        return;
      }
      change('image', file, file.type || 'application/octet-stream');
    };
    details.append(summary, presets, uploadLabel, help, status);
    mark();
    return details;
  }
  window.LinguaAvatar = {badge, picker};
})();
