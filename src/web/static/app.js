function toggleDetail(row) {
    const next = row.nextElementSibling;
    if (next && next.classList.contains('detail-row')) {
        next.style.display = next.style.display === 'none' ? '' : 'none';
    }
}
