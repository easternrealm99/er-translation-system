// ER翻译系统 · GNU AGPL v3.0. Display-only localization of API errors.
function erMessage(message) {
  if (!message) return '';
  const messages = {
    'Unauthorized': '身份验证失败，请重新登录。',
    'Not logged in': '请先登录。',
    'Forbidden': '没有操作权限。',
    'Realtime access required': '此账号尚未开通实时转录权限。',
    'Admin access required': '此操作需要管理员权限。',
    'Session not found': '找不到该场次。',
    'User not found': '找不到该用户。',
    'Invalid email address': '邮箱地址格式不正确。',
    'Invalid OTP format': '请输入六位数字验证码。',
    'Invalid or expired code': '验证码错误或已过期。',
    'Request a new sign-in code in this browser.': '请在当前浏览器重新获取登录验证码。',
    'Too many incorrect codes. Please wait before requesting a new code.': '验证码错误次数过多，请稍后重新获取。',
    'Failed to send email': '邮件发送失败，请检查邮件服务设置。',
    'Room already owned by another user': '此场次已被其他用户使用。',
    'Room already exists': '此场次已存在。',
    'No settings provided': '未提供要保存的设置。',
    'Rate limiter temporarily unavailable — please try again shortly': '服务暂不可用，请稍后重试。',
    'Cross-origin request rejected': '请求来源未获允许，请通过本机地址访问。',
  };
  const text = typeof message === 'string' ? message : JSON.stringify(message);
  return messages[text] || `服务返回错误：${text}`;
}
