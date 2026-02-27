(function(){
  const dz = document.getElementById('dropzone');
  if(!dz) return;

  const getParams = () => {
    const path = document.querySelector('input[name="path"]').value || '';
    const userIdInput = document.querySelector('input[name="user_id"]');
    const user_id = userIdInput ? userIdInput.value : '';
    return { path, user_id };
  };

  const uploadFiles = async (files) => {
    const { path, user_id } = getParams();
    const fd = new FormData();
    fd.append('path', path);
    if(user_id) fd.append('user_id', user_id);
    for (const f of files) fd.append('files', f, f.name);

    const resp = await fetch(window.location.origin + '/cloud/upload', {
      method: 'POST',
      body: fd
    });
    // 업로드 후 페이지 새로고침
    window.location.reload();
  };

  dz.addEventListener('dragover', (e)=>{ e.preventDefault(); dz.classList.add('dragover'); });
  dz.addEventListener('dragleave', ()=> dz.classList.remove('dragover'));
  dz.addEventListener('drop', (e)=>{
    e.preventDefault();
    dz.classList.remove('dragover');
    const files = e.dataTransfer.files;
    if (files && files.length) uploadFiles(files);
  });
  dz.addEventListener('click', ()=>{
    const input = document.createElement('input');
    input.type = 'file';
    input.multiple = true;
    input.onchange = ()=> uploadFiles(input.files);
    input.click();
  });
})();
