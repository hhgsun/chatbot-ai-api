const restify = require('restify');
const { BotFrameworkAdapter } = require('botbuilder');

// Bot adapter
const adapter = new BotFrameworkAdapter({
    appId: process.env.MicrosoftAppId || '',
    appPassword: process.env.MicrosoftAppPassword || ''
});

// Sunucu
const server = restify.createServer();
server.listen(process.env.port || process.env.PORT || 3978, () => {
    console.log(`\nByFinago Bot çalışıyor: http://localhost:3978`);
});

// Doğru yapı: async fonksiyon
server.post('/api/messages', async (req, res) => {
    await adapter.processActivity(req, res, async (context) => {
        if (context.activity.type === 'message') {
            const userMessage = context.activity.text;
            await context.sendActivity(`Bunu yazdınız: "${userMessage}"`);
        }
    });
});
