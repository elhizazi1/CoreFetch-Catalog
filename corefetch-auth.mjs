const ROUTES = new Set(['/api/auth/oauth', '/api/auth/oauth-v2', '/api/auth/firebase-token']);
const GH_USER = 'https://api.github.com/user';
const GH_OAUTH = 'https://github.com/login/oauth/access_token';
const ANDROID_CALLBACK = 'shizufetch://callback';
const AUD = 'https://identitytoolkit.googleapis.com/google.identity.identitytoolkit.v1.IdentityToolkit';
const enc = new TextEncoder();

export const isAuthRoute = path => ROUTES.has(path);
function json(body, status = 200, extra = {}) {
  return new Response(JSON.stringify(body), {status, headers: {
    'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff', ...extra
  }});
}
const bad = (error, status) => json({error}, status);
const b64 = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
const part = object => b64(enc.encode(JSON.stringify(object)));
class AuthUpstreamError extends Error {
  constructor(kind) { super(kind); this.kind = kind; }
}
async function boundedFetch(fetcher, url, init) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const resp = await fetcher(url,{...init,redirect:'manual',signal:controller.signal});
    if (resp.status >= 300 && resp.status < 400) {
      throw new AuthUpstreamError('github_unexpected_redirect');
    }
    return resp;
  } catch (error) {
    if (error instanceof AuthUpstreamError) throw error;
    throw new AuthUpstreamError(controller.signal.aborted ? 'github_timeout' : 'github_connection_error');
  } finally { clearTimeout(timeout); }
}
const runtimeFetch = (url, init) => globalThis.fetch(url, init);
async function oauthJson(res) {
  try {
    const value = await res.json();
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error();
    return value;
  } catch { throw new AuthUpstreamError('github_non_json_response'); }
}
const publicOAuthErrors = new Set([
  'incorrect_client_credentials','redirect_uri_mismatch','bad_verification_code',
  'unverified_user_email','unsupported_grant_type','access_denied'
]);
function diagnostic(reason,status) {
  return json({error:'GitHub OAuth exchange failed',reason},status);
}

export async function form(request) {
  if (!/^application\/x-www-form-urlencoded(?:\s*;|$)/i.test(request.headers.get('Content-Type') ?? '') || !request.body) return null;
  const reader = request.body.getReader();
  let size = 0, str = '';
  const decoder = new TextDecoder();
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > 16384) {
        await reader.cancel();
        return null;
      }
      str += decoder.decode(value,{stream:true});
    }
    return new URLSearchParams(str+decoder.decode());
  } finally {reader.releaseLock();}
}

async function signingKey(pem) {
  const src = pem.replace(/\\n/g,'\n').trim();
  const data = src.match(/^-----BEGIN PRIVATE KEY-----([\s\S]+)-----END PRIVATE KEY-----$/)?.[1];
  if (!data) throw new Error('Invalid key format');
  return crypto.subtle.importKey('pkcs8',Uint8Array.from(atob(data.replace(/\s/g,'')),c=>c.charCodeAt(0)),{name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'},false,['sign']);
}

async function firebase(params, env, fetcher, epoch) {
  const token = params.get('github_token');
  if (!token || params.getAll('github_token').length!==1 || !/^[!-~]{1,4096}$/.test(token)) return bad('Invalid GitHub credentials',400);
  if (!env.FIREBASE_CLIENT_EMAIL || !env.FIREBASE_PRIVATE_KEY || !/^[1-9][0-9]*$/.test(env.ADMIN_GITHUB_ID ?? '')) return bad('Authentication not configured',503);
  const res = await boundedFetch(fetcher,GH_USER,{headers:{
    Authorization:'Bearer '+token, Accept:'application/vnd.github+json','User-Agent':'CoreFetch-Authentication'
  }});
  if (res.status===401) return bad('Invalid GitHub credentials',401);
  if (!res.ok) return bad('GitHub authentication unavailable',502);
  const {login,id,type} = await res.json();
  if (type!=='User'||!Number.isSafeInteger(id)||id<1||typeof login!=='string'||!/^[A-Za-z0-9-]{1,39}$/.test(login)) return bad('Invalid GitHub identity',403);
  const uid = 'gh_'+login.toLowerCase();
  if (uid==='gh_elhizazi1' && String(id)!==env.ADMIN_GITHUB_ID) return bad('GitHub identity not allowed',403);
  return json({firebase_token:await signFirebaseCustomToken(env,uid,login,epoch),uid});
}

export async function signFirebaseCustomToken(env,uid,login,epoch) {
  const unsigned = part({alg:'RS256',typ:'JWT'})+'.'+part({
    iss:env.FIREBASE_CLIENT_EMAIL, sub:env.FIREBASE_CLIENT_EMAIL, aud:AUD,
    iat:epoch, exp:epoch+3600, uid, claims:{login}
  });
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5',await signingKey(env.FIREBASE_PRIVATE_KEY),enc.encode(unsigned));
  return unsigned+'.'+b64(new Uint8Array(sig));
}

async function oauth(params, env, fetcher, pkce) {
  const code=params.get('code');
  if (!code || params.getAll('code').length!==1 || !/^[A-Za-z0-9_-]{1,512}$/.test(code)) return bad('Invalid OAuth code',400);
  const clientId=pkce?env.GITHUB_APP_CLIENT_ID:env.GITHUB_CLIENT_ID;
  const secret=pkce?env.GITHUB_APP_CLIENT_SECRET:env.GITHUB_CLIENT_SECRET;
  if (!clientId || (!pkce&&!secret)) return bad('Authentication not configured',503);
  const body=new URLSearchParams({client_id:clientId,code,redirect_uri:ANDROID_CALLBACK});
  if (secret) body.set('client_secret',secret);
  if (pkce) {
    const verifier=params.get('code_verifier');
    if (!verifier||params.getAll('code_verifier').length!==1||!/^[A-Za-z0-9._~-]{43,128}$/.test(verifier)) return bad('Invalid code verifier',400);
    body.set('code_verifier',verifier);
  }
  const res=await boundedFetch(fetcher,GH_OAUTH,{
    method:'POST',body:body.toString(),headers:{
      Accept:'application/json','Content-Type':'application/x-www-form-urlencoded','User-Agent':'CoreFetch-Authentication'
    }
  });
  const value=await oauthJson(res);
  if(publicOAuthErrors.has(value.error)) {
    console.warn('CoreFetch OAuth provider:',value.error);
    return diagnostic(value.error,401);
  }
  if (!res.ok) return diagnostic('github_http_error',502);
  if(typeof value.access_token!=='string'||!value.access_token) return diagnostic('github_code_rejected',401);
  // Preserve the GitHub response contract expected by the Android client.
  const result={};
  for(const k of ['access_token','token_type','scope','expires_in','refresh_token','refresh_token_expires_in'])
    if(typeof value[k]==='string'||typeof value[k]==='number') result[k]=value[k];
  return json(result);
}

export async function handleAuth(request, env, {fetcher=runtimeFetch, epoch=Math.floor(Date.now()/1000)}={}) {
  const path=new URL(request.url).pathname;
  if(!isAuthRoute(path)) return bad('Not found',404);
  if(request.method!=='POST') return json({error:'Method not allowed'},405,{Allow:'POST'});
  try {
    const params=await form(request);
    if(!params) return bad('Invalid form body',400);
    return path.endsWith('firebase-token') ? await firebase(params,env,fetcher,epoch) : await oauth(params,env,fetcher,path.endsWith('oauth-v2'));
  } catch (error) {
    const reason=error instanceof AuthUpstreamError ? error.kind : 'auth_internal_error';
    console.warn('CoreFetch auth failure:',reason);
    return json({error:'Authentication unavailable',reason},502);
  }
}

