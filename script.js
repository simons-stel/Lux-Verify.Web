document.addEventListener('DOMContentLoaded', () => {
    const check = document.getElementById('human-check');
    const btn = document.getElementById('verify-btn');

    check.addEventListener('change', () => {
        btn.disabled = !check.checked;
    });

    btn.addEventListener('click', () => {
        // ここを '/login' ではなく '/captcha-page' に戻す！
        window.location.href = '/captcha-page';
    });
});