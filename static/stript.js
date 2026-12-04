function switchAddType(type) {
    const typeInput = document.getElementById('txTypeInput');
    if (typeInput) typeInput.value = type;

    ['expense', 'income', 'investment'].forEach(t => {
        const el = document.getElementById('seg-' + t);
        if (el) el.classList.toggle('active', t === type);
    });

    const items = document.querySelectorAll('.cat-grid-item');
    let firstVisible = null;
    items.forEach(item => {
        const ctype = item.getAttribute('data-ctype');
        const radio = item.querySelector('input[type="radio"]');
        if (ctype === type) {
            item.style.display = 'block';
            if (!firstVisible) firstVisible = radio;
        } else {
            item.style.display = 'none';
            if (radio) radio.checked = false;
        }
    });
    if (firstVisible) {
        firstVisible.checked = true;
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const typeInput = document.getElementById('txTypeInput');
    if (typeInput) {
        switchAddType(typeInput.value);
    }
});