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

// Cloudflare는 instance_type 대신 vCPU, 메모리(MiB), 디스크(MB)를 반환하기도 한다.
// https://developers.cloudflare.com/containers/platform/limits/
const sizes = [
  ["lite", 0.0625, 256, 2000],
  ["basic", 0.25, 1024, 4000],
  ["standard-1", 0.5, 4096, 8000],
  ["standard-2", 1, 6144, 12000],
  ["standard-3", 2, 8192, 16000],
  ["standard-4", 4, 12288, 20000],
];

function instanceSize(configuration) {
  if (configuration.instance_type) return configuration.instance_type;
  const { vcpu, memory_mib, disk } = configuration;
  const match = sizes.find(([, cpu, memory, storage]) =>
    cpu === vcpu && memory === memory_mib && storage === disk?.size_mb);
  if (!match) throw new Error("Cloudflare 응답에서 컨테이너 크기를 확인할 수 없습니다.");
  return match[0];
}

function observed(inputs, app) {
  const namespace = app.durable_objects?.namespace_id;
  if (!app.id || !app.name || !namespace || !Number.isInteger(app.max_instances)) {
    throw new Error("컨테이너 ID, 이름, 네임스페이스와 인스턴스 한도를 확인하세요.");
  }
  return { ...inputs, name: app.name, namespace,
    size: instanceSize(app.configuration), limit: app.max_instances };
}

export const provider = {
  async create(inputs) {
    const matches = await call(inputs.account, "?name=" + encodeURIComponent(inputs.name));
    let app = matches.find(item => item.name === inputs.name);
    if (!app) {
      app = await call(inputs.account, "", "POST", {
        name: inputs.name, scheduling_policy: "default", instances: 0, max_instances: inputs.limit,
        durable_objects: { namespace_id: inputs.namespace },
        configuration: { image: inputs.initialImage, instance_type: inputs.size },
      });
    }

    const outs = observed(inputs, app);
    if (outs.namespace !== inputs.namespace || outs.size !== inputs.size || outs.limit !== inputs.limit) {
      throw new Error("기존 컨테이너의 네임스페이스, 크기, 개수를 먼저 선언과 맞추세요.");
    }
    return { id: app.id, outs };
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
