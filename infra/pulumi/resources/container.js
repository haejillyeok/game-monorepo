import * as pulumi from "@pulumi/pulumi";

// Cloudflare 패키지에 Container Application 리소스가 없어 같은 API를 사용하는 공급자를 둔다.
async function call(account, path, method = "GET", payload) {
  const url = `https://api.cloudflare.com/client/v4/accounts/${account}/containers/applications${path}`;
  const response = await fetch(url, {
    method,
    headers: {
      Authorization: `Bearer ${process.env.CLOUDFLARE_API_TOKEN}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (method === "GET" && response.status === 404) return undefined;
  const data = await response.json();
  if (!response.ok || !data.success) {
    throw new Error(`Containers API ${method} ${path}: ${JSON.stringify(data.errors)}`);
  }
  return data.result;
}

function observed(inputs, app) {
  return { ...inputs, name: app.name, namespace: app.durable_objects?.namespace_id,
    size: app.configuration.instance_type, limit: app.max_instances };
}

const provider = {
  async create(inputs) {
    const matches = await call(inputs.account, "?name=" + encodeURIComponent(inputs.name));
    let app = matches.find(item => item.name === inputs.name);
    if (app) {
      if (app.durable_objects?.namespace_id !== inputs.namespace ||
          app.configuration.instance_type !== inputs.size || app.max_instances !== inputs.limit) {
        throw new Error("기존 컨테이너의 네임스페이스, 크기, 개수를 먼저 선언과 맞추세요.");
      }
    } else {
      app = await call(inputs.account, "", "POST", {
        name: inputs.name, scheduling_policy: "default", instances: 0, max_instances: inputs.limit,
        durable_objects: { namespace_id: inputs.namespace },
        configuration: { image: inputs.initialImage, instance_type: inputs.size },
      });
    }
    return { id: app.id, outs: observed(inputs, app) };
  },
  async read(id, inputs) {
    const app = await call(inputs.account, "/" + id);
    return app ? { id, props: observed(inputs, app) } : { id: undefined };
  },
  async diff(id, olds, news) {
    const replaces = ["account", "name", "namespace"].filter(key => olds[key] !== news[key]);
    return { replaces, changes: replaces.length > 0 || olds.size !== news.size || olds.limit !== news.limit };
  },
  async update(id, olds, news) {
    const path = "/" + id;
    const app = await call(news.account, path);
    // 인프라 변경 시 마지막으로 배포된 이미지를 유지한다.
    const configuration = { ...app.configuration, instance_type: news.size };
    await call(news.account, path, "PATCH", { configuration, max_instances: news.limit });
    if (olds.size !== news.size) {
      await call(news.account, path + "/rollouts", "POST", {
        description: "Pulumi container resize", kind: "full_auto", strategy: "rolling",
        step_percentage: 100, target_configuration: configuration,
      });
    }
    return { outs: news };
  },
  async delete(id, props) {
    await call(props.account, "/" + id, "DELETE");
  },
};

export class ContainerApplication extends pulumi.dynamic.Resource {
  constructor(name, args) {
    super(provider, name, args, { protect: true });
  }
}
